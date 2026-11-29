import asyncio
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from bot.attachments import ChannelAttachments
from core.attachment_index import AttachmentIndex


class AttachmentHistoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_completed_download_can_exceed_discord_metadata(self):
        payload = b"actual attachment bytes"
        attachment = SimpleNamespace(id=3, size=len(payload) - 1, url="https://example.invalid/file")

        async def iter_chunked(_):
            yield payload[:8]
            yield payload[8:]

        session = Mock()
        request = session.get.return_value = AsyncMock()
        response = request.__aenter__.return_value
        response.raise_for_status = Mock()
        response.content.iter_chunked = iter_chunked
        worker = ChannelAttachments.__new__(ChannelAttachments)
        with patch("bot.attachments.aiohttp.ClientSession") as factory:
            factory.return_value.__aenter__.return_value = session
            result = await worker._fingerprint(attachment)
        self.assertEqual(result.sha256, sha256(payload).digest())

    async def test_automatic_batches_resume_from_saved_position(self):
        with tempfile.TemporaryDirectory() as folder:
            index = AttachmentIndex(Path(folder) / "history.sqlite3")
            index.initialize()
            index.advance_history(10, 1)
            worker = ChannelAttachments.__new__(ChannelAttachments)
            worker.index = AttachmentIndex(index.path)
            worker.channels = frozenset({10})
            worker._history_wakeup = asyncio.Event()
            worker.index_message = AsyncMock(return_value=(1, 0))

            async def history(*, limit, after, before, oldest_first):
                self.assertTrue(oldest_first)
                self.assertIsNotNone(before)
                for message_id in [i for i in (1, 2, 3) if i > after.id][:limit]:
                    yield SimpleNamespace(id=message_id)

            channel = SimpleNamespace(
                id=10, history=history, guild=SimpleNamespace(me=object()),
                permissions_for=Mock(return_value=SimpleNamespace(
                    view_channel=True, read_message_history=True
                )),
            )
            worker.bot = SimpleNamespace(wait_until_ready=AsyncMock(), get_channel=Mock(return_value=channel))

            worker.index_message.side_effect = OSError("temporary failure")
            with self.assertRaises(OSError):
                await worker._index_history_batch(channel)
            self.assertEqual(index.history_position(10), 1)
            worker.index_message.reset_mock(side_effect=True)

            finished = asyncio.Event()
            index_batch = worker._index_history_batch

            async def observe_batch(channel):
                has_more = await index_batch(channel)
                if not has_more:
                    finished.set()
                return has_more

            worker._index_history_batch = observe_batch
            with patch("bot.attachments.HISTORY_BATCH_SIZE", 1), patch(
                "bot.attachments.HISTORY_CHANNEL_TYPES", (SimpleNamespace,)
            ):
                task = asyncio.create_task(worker.run_history_index())
                try:
                    await asyncio.wait_for(finished.wait(), timeout=5)
                finally:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)

            self.assertEqual(index.history_position(10), 3)
            self.assertEqual([call.args[0].id for call in worker.index_message.await_args_list], [2, 3])
