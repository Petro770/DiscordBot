import asyncio
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from urllib.parse import urlencode

from PIL import Image

from bot.handlers import MessageHandlers
from scrapers.temu import fetch_product_preview, product_url
from scrapers.temu_card import _read_card, card_fields, read_public_card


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

    async def test_share_keeps_large_product_image_and_reads_public_card_on_login_redirect(self):
        target = "https://eu.temu.com/goods.html?" + urlencode({
            "goods_id": "1234", "thumb_url": IMAGE, "share_img": COVER,
        })
        session = session_for(response(307, target), response(302, "/login.html"))
        with patch("scrapers.temu.read_public_card", return_value={"card_price": "10,67 €"}) as ocr:
            self.assertEqual(await fetch_product_preview(session, SHARE), {
                "image": IMAGE, "card_url": COVER, "card_price": "10,67 €",
            })
        ocr.assert_awaited_once_with(session, COVER)
        self.assertEqual([x.args[0] for x in session.get.call_args_list], [SHARE, DIRECT])
        self.assertTrue(all(not x.kwargs["allow_redirects"] for x in session.get.call_args_list))

    async def test_unavailable_page_or_ocr_keeps_the_public_image(self):
        target = DIRECT + "&" + urlencode({"share_img": COVER})
        session = session_for(response(307, target), response(403), response(404))
        self.assertEqual(await fetch_product_preview(session, SHARE), {"image": COVER, "card_url": COVER})
        self.assertFalse(session.get.call_args.kwargs["allow_redirects"])
        session = session_for(response(307, target))
        with patch("scrapers.temu.read_public_card") as ocr:
            self.assertEqual((await fetch_product_preview(session, SHARE, include_details=False))["image"], COVER)
            session.get.assert_called_once()
            ocr.assert_not_awaited()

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

    async def test_verified_public_title_description_and_rejected_login_or_other_product(self):
        target = DIRECT + "&" + urlencode({"thumb_url": IMAGE, "share_img": "https://bad.example/x.png"})
        page = ('<meta property="og:url" content="' + DIRECT + '"><meta property="og:title" content="Pöytälamppu">'
                '<meta property="og:description" content="Säädettävä varsi">')
        session = session_for(response(307, target), response(body=page.encode()))
        self.assertEqual(await fetch_product_preview(session, SHARE), {
            "image": IMAGE, "title": "Pöytälamppu", "description": "Säädettävä varsi",
        })
        for invalid in (page.replace("1234", "999"), page.replace("Pöytälamppu", "Sign in to Temu")):
            session = session_for(response(307, target), response(body=invalid.encode()))
            self.assertEqual(await fetch_product_preview(session, SHARE), {"image": IMAGE})

    def test_only_unambiguous_card_numbers_are_returned(self):
        self.assertEqual(card_fields("10,67 €\n4,8 ★ (3,9 t.+)"), {
            "card_price": "10,67 €", "card_rating": "4,8 ★ (3,9 t.+)",
        })
        self.assertEqual(card_fields("€10.67   4.8 (3.9K+)")["card_price"], "10,67 €")
        for uncertain in ("10,67 4,8", "19,99 € 10,67 €", "£10.67", "arvio 9,8 ★", ""):
            self.assertEqual(card_fields(uncertain), {})

    async def test_card_image_ocr_input_is_bounded(self):
        image_response = response(body=b"image")
        image_response.content_type = "image/png"
        image_response.content_length = None
        with patch("scrapers.temu_card._read_card", return_value={"card_price": "10,67 €"}) as read:
            self.assertEqual(await read_public_card(session_for(image_response), COVER), {"card_price": "10,67 €"})
            read.assert_called_once_with(b"image")
            image_response.content_length = 5 * 1024 * 1024
            self.assertEqual(await read_public_card(session_for(image_response), COVER), {})
            image_response.content_length = None
            image_response.content.readexactly = AsyncMock(return_value=b"over limit")
            self.assertEqual(await read_public_card(session_for(image_response), COVER), {})
            read.assert_called_once()

    def test_decoded_pixels_go_to_local_ocr_and_ocr_failure_is_optional(self):
        data = BytesIO()
        with Image.new("RGB", (40, 30), "white") as image:
            image.save(data, format="JPEG")
        with patch("scrapers.temu_card.shutil.which", return_value="tesseract"), patch(
            "scrapers.temu_card.subprocess.run", return_value=SimpleNamespace(
                returncode=0, stdout="10,67 €\n4,8 ★ (3,9 t.+)".encode(),
            )
        ) as process:
            self.assertEqual(_read_card(data.getvalue()), {"card_price": "10,67 €", "card_rating": "4,8 ★ (3,9 t.+)"})
            with Image.open(BytesIO(process.call_args.kwargs["input"])) as pixels:
                self.assertEqual((pixels.format, pixels.mode), ("PNG", "L"))
            process.side_effect = OSError()
            self.assertEqual(_read_card(data.getvalue()), {})
            self.assertEqual(_read_card(b"broken raster"), {})
            self.assertEqual(process.call_count, 2)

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
            fetch.return_value = {"image": IMAGE, "title": "Tuote", "description": "Kuvaus",
                                  "card_url": COVER, "card_price": "10,67 €", "card_rating": "4,8 ★ (3,9 t.+)"}
            await handler.handle_temu(message, SHARE, delete_original=True, forward_channel_id=42)
            embed = sender.send.call_args.kwargs["embed"]
            self.assertEqual(embed.image.url, IMAGE)
            self.assertEqual(embed.thumbnail.url, COVER)
            self.assertEqual(embed.author.url, COVER)
            self.assertEqual(embed.description, "Kuvaus")
            self.assertEqual([(f.name, f.value) for f in embed.fields],
                             [("Hinta jakokortissa", "10,67 €"), ("Arvio jakokortissa", "4,8 ★ (3,9 t.+)")])
            self.assertEqual(type(fetch.await_args.args[0].cookie_jar).__name__, "DummyCookieJar")
            self.assertTrue(fetch.await_args.kwargs["include_details"])
            sender.delete_original.assert_awaited_once()
            sender.delete_original.reset_mock()
            fetch.return_value = {}
            await handler.handle_temu(message, SHARE, delete_original=True, forward_channel_id=42)
            self.assertNotIn("embed", sender.send.call_args.kwargs)
            self.assertNotIn("forward_channel_id", send.call_args.kwargs)
            sender.delete_original.assert_not_awaited()

    async def test_content_off_only_displays_product_photo(self):
        handler = MessageHandlers(Mock(), Mock(), Mock())
        with (patch("bot.handlers.should_include_content", return_value=False), patch("bot.handlers.Send") as send,
              patch("bot.handlers.fetch_temu_preview", return_value={
                  "image": IMAGE, "card_url": COVER, "title": "Tuote", "card_price": "10,67 €",
              }) as fetch):
            send.return_value.send = AsyncMock(return_value=True)
            send.return_value.delete_original = AsyncMock()
            await handler.handle_temu(SimpleNamespace(author=SimpleNamespace(id=1)), SHARE)
        embed = send.return_value.send.await_args.kwargs["embed"]
        self.assertFalse(fetch.await_args.kwargs["include_details"])
        self.assertEqual(embed.title, "Temu-tuote")
        self.assertEqual(embed.image.url, IMAGE)
        self.assertFalse(embed.fields)
        self.assertIsNone(embed.author.url)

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
