import sqlite3
import tempfile
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from bot.ollama import _prepare_indexed_image, supports_attachment_interpretation

from core.attachment_index import AttachmentIndex, Fingerprint


class ImageInterpretationTests(unittest.TestCase):
    def test_indexed_images_share_interpretation_by_exact_hash(self):
        with tempfile.TemporaryDirectory() as folder:
            index = AttachmentIndex(Path(folder) / "attachments.sqlite3")
            index.initialize()
            digest = b"a" * 32
            image = Fingerprint(digest, phash=b"b" * 8)
            index.save(1, 10, 100, "file.txt", Fingerprint(b"c" * 32))
            index.save(2, 20, 200, "outside.png", image)
            index.save(1, 11, 101, "existing.png", image)
            index.save(1, 12, 102, "copy.png", image)
            index.initialize()

            candidate = index.next_image_to_interpret(frozenset({1}), 0)
            self.assertEqual(candidate[1:], (1, 11, 101, digest))
            self.assertEqual(index.next_image_to_interpret(frozenset({1}), candidate[0])[3], 102)

            index.save_image_interpretation(digest, "Kuvassa näkyy puu.", "vision")
            index.save_image_interpretation(digest, "Toinen tulkinta", "other")
            self.assertIsNone(index.next_image_to_interpret(frozenset({1, 2}), 0))
            with closing(sqlite3.connect(index.path)) as db:
                self.assertEqual(
                    db.execute("SELECT description, model FROM image_interpretations").fetchall(),
                    [("Kuvassa näkyy puu.", "vision")],
                )


    def test_large_attachment_is_resized_before_model_request(self):
        with BytesIO() as original, Image.new("RGB", (2048, 1536), "red") as image:
            image.save(original, format="PNG", compress_level=0)
            attachment = SimpleNamespace(content_type="image/png", size=original.tell())
            self.assertGreater(attachment.size, 8 * 1024 * 1024)
            self.assertTrue(supports_attachment_interpretation(attachment))
            original.seek(0)
            prepared = _prepare_indexed_image(original)

        self.assertLess(len(prepared), 8 * 1024 * 1024)
        with BytesIO(prepared) as data, Image.open(data) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertEqual(image.size, (1536, 1152))

    def test_small_attachment_is_sent_in_original_format(self):
        with BytesIO() as original, Image.new("RGBA", (24, 16), (255, 0, 0, 64)) as image:
            image.save(original, format="PNG")
            original.seek(0)
            self.assertEqual(_prepare_indexed_image(original), original.getvalue())


    def test_image_samples_are_scoped_to_channel_and_author(self):
        with tempfile.TemporaryDirectory() as folder:
            index = AttachmentIndex(Path(folder) / "attachments.sqlite3")
            index.initialize()
            image = Fingerprint(b"a" * 32, phash=b"b" * 8)
            for channel, message, author in [(1, 10, 100), (1, 11, 200), (2, 12, 100)]:
                index.save(channel, message, message + 10, "photo.png", image)
                index.save_message_author(channel, message, author, False)
            index.save_image_interpretation(image.sha256, "Koiran kuva.", "vision")

            self.assertEqual(index.sample_user_images(1, 100), [(10, 20, "Koiran kuva.")])
            self.assertEqual(index.sample_user_images(1, 300), [])
            self.assertEqual(index.sample_user_images(1, 100, ("KOIR",)), [(10, 20, "Koiran kuva.")])
            self.assertEqual(index.sample_user_images(1, 100, ("meem",)), [])
