import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from instaloader.exceptions import LoginRequiredException
from PIL import Image

from core.models import NonRetryableError, VideoInfo
from downloaders import instagram


class InstagramPreviewTests(unittest.IsolatedAsyncioTestCase):
    url = "https://www.instagram.com/p/Example_123/?evlk=test=="
    canonical = "https://www.instagram.com/p/Example_123/"
    media = "https://scontent.cdninstagram.com/photo.jpg?a=1&b=2"

    async def test_login_requirement_falls_back_to_public_image(self):
        image = BytesIO()
        Image.new("RGB", (4, 4), "red").save(image, "JPEG")
        data = image.getvalue()
        page = b'<meta content="https://scontent.cdninstagram.com/photo.jpg?a=1&amp;b=2" property="og:image">'
        with (
            patch.object(instagram.instaloader.Post, "from_shortcode", side_effect=LoginRequiredException()),
            patch.object(instagram, "_read_public_preview_resource", side_effect=[page, data]) as fetch,
        ):
            result = await instagram.download_instagram(self.url)
        path = Path(result.filepath)
        self.addCleanup(path.unlink, missing_ok=True)
        self.assertEqual(fetch.call_args_list[0].args[0], self.canonical)
        self.assertEqual(fetch.call_args_list[1].args[0], self.media)
        self.assertEqual(result.source_url, self.canonical)
        self.assertFalse(result.is_video)
        self.assertIn("esikatselu", result.filename)
        self.assertEqual(path.read_bytes(), data)

    async def test_original_download_takes_precedence(self):
        original = VideoInfo("/test", "original.jpg", is_video=False)
        with (
            patch.object(instagram, "_download_sync", return_value=original) as download,
            patch.object(instagram, "_download_public_preview") as preview,
        ):
            self.assertIs(await instagram.download_instagram(self.url), original)
        download.assert_called_once_with("Example_123", self.url)
        preview.assert_not_called()

    async def test_no_preview_reports_login_not_private(self):
        with (
            patch.object(instagram.instaloader.Post, "from_shortcode", side_effect=LoginRequiredException()),
            patch.object(instagram, "_read_public_preview_resource", return_value=b"<html></html>"),
        ):
            with self.assertRaises(NonRetryableError) as error:
                await instagram.download_instagram(self.url)
        self.assertIn("kirjautumisen", error.exception.user_facing)
        self.assertNotIn("yksityinen", error.exception.user_facing)

    async def test_reel_login_failure_is_not_replaced_by_a_still_image(self):
        with (
            patch.object(instagram, "_download_reel", return_value=None),
            patch.object(instagram.instaloader.Post, "from_shortcode", side_effect=LoginRequiredException()),
            patch.object(instagram, "_download_public_preview") as preview,
        ):
            with self.assertRaises(NonRetryableError):
                await instagram.download_instagram("https://www.instagram.com/reel/Example_123/")
        preview.assert_not_called()

    def test_preview_ignores_offsite_and_invalid_images(self):
        for target in ("https://cdninstagram.com.example.org/test.jpg", "https://127.0.0.1/test.jpg",
                       "https://user@scontent.cdninstagram.com/test.jpg", "http://scontent.cdninstagram.com/test.jpg"):
            with self.subTest(target=target), patch.object(
                instagram, "_read_public_preview_resource",
                return_value=f'<meta property="og:image" content="{target}">'.encode(),
            ) as fetch:
                self.assertIsNone(instagram._download_public_preview("Example_123"))
                self.assertEqual(fetch.call_count, 1)
        with patch.object(instagram, "_read_public_preview_resource", side_effect=[
            f'<meta property="og:image" content="{self.media}">'.encode(), b"not an image",
        ]):
            self.assertIsNone(instagram._download_public_preview("Example_123"))

    def test_preview_resource_disables_redirects_and_caps_response(self):
        self.assertIsNone(instagram._NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.org"))
        with patch.object(instagram, "build_opener") as build:
            response = build.return_value.open.return_value.__enter__.return_value
            response.status = 200
            response.headers.get_content_type.return_value = "text/html"
            response.read.return_value = b"12345"
            self.assertEqual(instagram._read_public_preview_resource(self.canonical, {"text/html"}, 4), b"")
            response.read.assert_called_once_with(5)
