import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock, call, patch

import discord

from bot.ollama import OllamaReplies
from core.attachment_index import AttachmentIndex, Fingerprint


class ImageHistoryLookupTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.index = AttachmentIndex(Path(folder.name) / "attachments.sqlite3")
        self.index.initialize()
        self.sources = {}
        self.channel = SimpleNamespace(
            id=10, typing=MagicMock(), fetch_message=AsyncMock(side_effect=self.sources.__getitem__),
            permissions_for=Mock(return_value=SimpleNamespace(read_message_history=True)),
        )
        self.message = SimpleNamespace(
            id=50, channel=self.channel, guild=object(), author=SimpleNamespace(id=5, bot=False),
            content="<@2> missä on <@42> meemit?", mentions=[], attachments=[], reference=None,
            type=discord.MessageType.default, reply=AsyncMock(return_value=SimpleNamespace(id=51)),
        )
        self.replies = OllamaReplies(attachment_index=self.index)
        for key, value in (("ATTACHMENT_INDEX_CHANNEL_IDS", {10}), ("OLLAMA_CHANNEL_IDS", {10}),
                           ("ENABLE_OLLAMA_INTENT_ROUTING", True)):
            setting = patch("config." + key, value)
            setting.start()
            self.addCleanup(setting.stop)

    def add_image(self, message_id, description, *, filename="image.png", author=42, channel=10):
        image = Fingerprint(message_id.to_bytes(32, "big"), phash=b"p" * 8)
        attachment = SimpleNamespace(id=message_id + 100, filename=filename)
        self.index.save(channel, message_id, attachment.id, filename, image)
        self.index.save_message_author(channel, message_id, author, False)
        if description:
            self.index.save_image_interpretation(image.sha256, description, "vision")
        self.sources[message_id] = SimpleNamespace(
            id=message_id, author=SimpleNamespace(id=author), attachments=[attachment],
            jump_url=f"https://discord.com/channels/1/{channel}/{message_id}",
        )

    async def lookup(self, terms=("meem",)):
        return await self.replies._answer_image_history(
            self.message, 42, (10, 50), terms=terms, question="missä on <@42> meemit?",
        )

    async def test_reported_question_finds_captioned_joke_through_handle(self):
        joke = "Kuvateksti lupaa viiden minuutin tauon. Seuraavassa ruudussa onkin maanantai."
        self.add_image(1, joke)
        for message_id in range(2, 13):
            self.add_image(message_id, "Puutarhapolku.")
        self.add_image(13, "Meemi toiselta henkilöltä.", author=7)
        self.add_image(14, "Meemi toiselta kanavalta.", channel=20)
        self.add_image(15, None)

        async def ollama(prompt, system, hosts, **kwargs):
            if not prompt.startswith("{"):
                self.assertEqual(prompt, "missä on HENKILÖ meemit?")
                return '{"action":"image_history","terms":["meem"]}', ("host", "model")
            data = json.loads(prompt)
            if "ehdokkaat" in data:
                choices = data["ehdokkaat"]
                self.assertTrue(kwargs["json_response"] and kwargs["allow_vision_text"])
                self.assertEqual(len(choices), 8)
                self.assertEqual(choices[0]["kuvaus"], joke)
                self.assertTrue(all(item["kuvaus"] in (joke, "Puutarhapolku.") for item in choices))
                return json.dumps({"osuma": choices[0]["numero"]}), ("host", "model")
            self.assertEqual(data["kuvaus"], joke)
            self.assertIn(self.replies._system_prompt, system)
            return "Viiden minuutin tauko venähti maanantaihin asti.", ("host", "model")

        with patch("bot.ollama._generate", side_effect=ollama), patch("bot.ollama.trace") as trace:
            await self.replies.handle(self.message, 2)
        answer = self.message.reply.await_args.args[0]
        self.assertIn("maanantaihin", answer)
        self.assertIn(self.sources[1].jump_url, answer)
        trace.assert_has_calls([
            call("intent_image_history", 50),
            call("image_history_search", 50, channel_id=10, author_id=42, search_terms=["meem"],
                 described_count=12, keyword_count=0),
            call("image_history_compare", 50, candidate_count=8),
            call("image_history_selected", 50, match_type="semantic", source_message_id=1),
            call("finished", 50, outcome="success"),
        ], any_order=True)

    async def test_filename_hit_and_unfiltered_query_skip_semantic_comparison(self):
        self.add_image(1, "Kuvassa on koira.", filename="DOG_MEME.png")
        with patch("bot.ollama._generate", return_value=None) as generate:
            for terms in (("meem",), ()):
                answer, outcome = await self.lookup(terms)
                self.assertIn(self.sources[1].jump_url, answer)
                self.assertIn("Kuvassa on koira.", answer)
                self.assertEqual(outcome, "fallback")
                self.assertFalse(generate.await_args.kwargs.get("json_response"))
        self.assertEqual(generate.await_count, 2)

    async def test_missing_descriptions_and_missing_access(self):
        self.add_image(1, None)
        self.add_image(2, "Koira.", author=7)
        with patch("bot.ollama._generate") as generate:
            self.assertEqual((await self.lookup())[1], "image_history_empty")
            self.channel.permissions_for.return_value.read_message_history = False
            with patch.object(self.index, "image_history_sample") as search:
                self.assertIn("lukuoikeuden", (await self.lookup())[0])
                search.assert_not_called()
            self.channel.fetch_message.assert_not_awaited()
            generate.assert_not_awaited()

    async def test_unavailable_sources_are_excluded_before_comparing(self):
        self.add_image(1, "Meemi poistuneessa viestissä.")
        self.add_image(2, "Poistettu liite.")
        self.add_image(3, "Väärä lähettäjä.")
        self.add_image(4, "Maisema.")
        self.sources[2].attachments.clear()
        self.sources[3].author.id = 8

        async def fetch(message_id):
            if message_id == 1:
                raise discord.NotFound(SimpleNamespace(status=404, reason="missing"), "missing")
            return self.sources[message_id]

        self.channel.fetch_message.side_effect = fetch
        with patch("bot.ollama._generate", return_value=('{"osuma":0}', ("host", "model"))) as generate:
            answer, outcome = await self.lookup()
            self.assertEqual(outcome, "image_history_no_match")
            self.assertIn("1/4", answer)
            self.assertNotIn("discord.com", answer)
            choices = json.loads(generate.await_args.args[0])["ehdokkaat"]
            self.assertEqual([item["kuvaus"] for item in choices], ["Maisema."])
            self.sources[4].attachments.clear()
            self.assertEqual((await self.lookup())[1], "image_history_source_error")
            generate.assert_awaited_once()

    async def test_invalid_selection_or_timeout_does_not_link_an_unrelated_image(self):
        self.add_image(1, "Polkupyörä.")
        for raw in ('{"osuma":2}', '{"osuma":true}', '[]', 'teksti', None, asyncio.TimeoutError()):
            with self.subTest(raw=raw), patch("bot.ollama._generate") as generate:
                if isinstance(raw, Exception):
                    generate.side_effect = raw
                else:
                    generate.return_value = (raw, ("host", "model")) if raw else None
                answer, outcome = await self.lookup()
                self.assertEqual(outcome, "image_history_model_error")
                self.assertNotIn("discord.com", answer)
                generate.assert_awaited_once()
