import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from urllib.parse import urlencode

from bot.handlers import MessageHandlers
from scrapers.temu import fetch_product_preview, product_url


SHARE = "https://share.temu.com/Test123"
DIRECT = "https://www.temu.com/goods.html?goods_id=1234"
IMAGE = "https://img.kwcdn.com/product/fancy/example.jpg"
COVER = "https://img-eu.kwcdn.com/goods-detail-img/sharing.png"


def response(status=200, location=None, body=b""):
    obj = Mock(status=status, headers={} if location is None else {"Location": location}, content_type="text/html")
    obj.content.readexactly = AsyncMock(side_effect=asyncio.IncompleteReadError(body, 512 * 1024))
    return obj


def session_for(*responses):
    session = Mock()
    contexts = []
    for obj in responses:
        context = Mock()
        context.__aenter__ = AsyncMock(return_value=obj)
        context.__aexit__ = AsyncMock(return_value=False)
        contexts.append(context)
    session.get.side_effect = contexts
    return session


class TemuTests(unittest.IsolatedAsyncioTestCase):
    def test_normalizes_links(self):
        self.assertEqual(product_url(SHARE + "?thumb_url=https://bad.example/x.jpg"), SHARE)
        self.assertEqual(product_url("https://www.temu.com/fi/test-g-1234.html?x=5"), DIRECT)
        self.assertEqual(product_url("https://eu.temu.com/goods.html?goods_id=1234&aff=x"), DIRECT)
        for url in ("https://temu.com/", "https://share.temu.com/invite/foo",
                    "https://share.temu.com.evil.example/Test123", "https://a@share.temu.com/Test123",
                    "https://eu.temu.com/goods.html?goods_id=1&goods_id=2"):
            self.assertIsNone(product_url(url), url)

    async def test_share_uses_product_image_not_social_cover(self):
        target = "https://eu.temu.com/goods.html?" + urlencode({
            "goods_id": "1234", "thumb_url": IMAGE, "share_img": COVER,
        })
        session = session_for(response(307, target))
        self.assertEqual(await fetch_product_preview(session, SHARE), {"image": IMAGE})
        session.get.assert_called_once()
        self.assertFalse(session.get.call_args.kwargs["allow_redirects"])

    async def test_blocked_redirect_and_untrusted_image(self):
        for target in ("https://not-temu.example/goods.html?goods_id=1234",
                       "https://www.temu.com/promo.html?goods_id=1234"):
            session = session_for(response(307, target))
            self.assertEqual(await fetch_product_preview(session, SHARE), {})
            self.assertEqual(session.get.call_count, 1)
        evil = urlencode({"goods_id": "1234", "thumb_url": "https://img.kwcdn.com.bad.example/product/a.jpg"})
        session = session_for(response(307, "https://www.temu.com/goods.html?" + evil), response(403))
        self.assertEqual(await fetch_product_preview(session, SHARE), {})
        self.assertEqual(session.get.call_args.args[0], DIRECT)

    async def test_direct_product_metadata_and_foreign_product(self):
        body = f'<meta property="og:title" content="Tuote"><meta itemprop="image" content="{IMAGE}">'.encode()
        session = session_for(response(body=body))
        self.assertEqual(await fetch_product_preview(session, DIRECT), {"image": IMAGE, "title": "Tuote"})
        session = session_for(response(302, "/goods.html?goods_id=9999"))
        self.assertEqual(await fetch_product_preview(session, DIRECT), {})
        self.assertEqual(session.get.call_count, 1)

    async def test_discord_uses_large_image_and_keeps_original_on_failure(self):
        handler = MessageHandlers(Mock(), Mock(), Mock())
        message = SimpleNamespace(author=SimpleNamespace(id=1))
        with (patch.object(handler, "get_session", new_callable=AsyncMock),
              patch("bot.handlers.should_include_content", return_value=True),
              patch("bot.handlers.Send") as send,
              patch("bot.handlers.fetch_temu_preview", new_callable=AsyncMock) as fetch):
            sender = send.return_value
            sender.send = AsyncMock(return_value=True)
            sender.delete_original = AsyncMock()
            fetch.return_value = {"image": IMAGE, "title": "Tuote"}
            await handler.handle_temu(message, SHARE, delete_original=True, forward_channel_id=42)
            embed = sender.send.call_args.kwargs["embed"]
            self.assertEqual(embed.image.url, IMAGE)
            self.assertIsNone(embed.thumbnail.url)
            sender.delete_original.assert_awaited_once()
            sender.delete_original.reset_mock()
            fetch.return_value = {}
            await handler.handle_temu(message, SHARE, delete_original=True, forward_channel_id=42)
            self.assertNotIn("embed", sender.send.call_args.kwargs)
            self.assertNotIn("forward_channel_id", send.call_args.kwargs)
            sender.delete_original.assert_not_awaited()

    async def test_routes_tagged_and_reacted_temu_links(self):
        bot = SimpleNamespace(user=SimpleNamespace(id=99))
        handler = MessageHandlers(bot, Mock(), Mock())
        message = SimpleNamespace(content=SHARE, mentions=[bot.user], channel=Mock())
        with (patch("user.settings.is_unohdaminut", return_value=False),
              patch("core.help.handle_help", new_callable=AsyncMock, return_value=False),
              patch("user.settings.handle_setting_command", new_callable=AsyncMock, return_value=False),
              patch("bot.handlers.config.ENABLE_TEMU", True),
              patch.object(handler, "handle_temu", new_callable=AsyncMock) as handle,
              patch.object(handler, "_start_pending_url", new_callable=AsyncMock) as pending):
            self.assertTrue(await handler.route_message(message, []))
            handle.assert_awaited_once()
            handle.reset_mock()
            message.mentions = []
            self.assertTrue(await handler.route_message(message, []))
            pending.assert_awaited_once_with(message, SHARE, [], delete_original=False)
            await handler._trigger_url(SimpleNamespace(url=SHARE, delete_original=False), message, audio_only=False)
            handle.assert_awaited_once_with(message, SHARE, delete_original=False)
