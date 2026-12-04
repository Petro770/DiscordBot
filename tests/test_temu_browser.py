import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, Mock, patch

from tools.temu_browser import HOME_URL, manual_url, open_browser


class TemuBrowserTests(unittest.IsolatedAsyncioTestCase):
    def test_only_local_home_or_known_product_links_can_be_opened(self):
        self.assertEqual(manual_url("  "), HOME_URL)
        self.assertEqual(manual_url("https://share.temu.com/Test123?x=y"), "https://share.temu.com/Test123")
        for value in ("https://example.org/", "file:///example", "https://temu.com.evil.example/goods.html?goods_id=5"):
            self.assertIsNone(manual_url(value))

    async def test_persistent_window_reuses_its_own_profile_and_waits_for_manual_close(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            chromium = Mock(executable_path=__file__)
            for url in (HOME_URL, "https://share.temu.com/Test123"):
                page = Mock()
                loaded = asyncio.Event()
                async def navigate(*args, **kwargs):
                    loaded.set()
                page.goto = AsyncMock(side_effect=navigate)
                context = Mock(pages=[page], close=AsyncMock())
                chromium.launch_persistent_context = AsyncMock(return_value=context)
                manager = AsyncMock()
                manager.__aenter__.return_value = Mock(chromium=chromium)
                stop = asyncio.Event()
                with patch("playwright.async_api.async_playwright", return_value=manager):
                    task = asyncio.create_task(open_browser(url, root, stop))
                    await asyncio.wait_for(loaded.wait(), 2)
                    self.assertFalse(task.done())
                    if url == HOME_URL:
                        stop.set()
                    else:
                        context.on.call_args.args[1](context)
                    self.assertEqual(await asyncio.wait_for(task, 2), 0)
                args = chromium.launch_persistent_context.await_args.kwargs
                self.assertEqual(args["user_data_dir"], root / "chromium")
                self.assertFalse(args["headless"])
                self.assertTrue(args["chromium_sandbox"])
                page.goto.assert_awaited_once_with(url, wait_until="commit", timeout=15000)
                context.close.assert_awaited_once()

    def test_panel_opens_browser_only_after_local_input(self):
        from gui_launcher import BotManagerApp, QProcess
        panel = Mock()
        panel._temu_browser.state.return_value = QProcess.ProcessState.NotRunning
        with patch("gui_launcher.QInputDialog.getText", side_effect=[("", False), ("", True)]):
            BotManagerApp._open_temu_browser(panel)
            panel._temu_browser.start.assert_not_called()
            BotManagerApp._open_temu_browser(panel)
        self.assertEqual(panel._temu_browser.start.call_args.args[1], ["-m", "tools.temu_browser", HOME_URL])
        panel._temu_browser.state.return_value = QProcess.ProcessState.Running
        BotManagerApp._open_temu_browser(panel)
        panel._temu_browser.start.assert_called_once()
