"""Resolve an exact Discord attachment to its cached AI description."""
import asyncio
import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class ImageContext:
    description: str
    model: str
    source_message_id: int
    attachment_id: int
    source_url: str


class ImageContextResolver:
    def __init__(self, index):
        self.index = index

    async def resolve(self, request, source, attachment):
        if self.index is None or request.guild is None:
            return None
        if source.channel.id != request.channel.id:
            return None
        if not request.channel.permissions_for(request.author).read_message_history:
            return None
        try:
            row = await asyncio.to_thread(self.index.image_context, source.channel.id,
                                          source.id, attachment.id)
        except sqlite3.Error:
            return None
        if not row or not row[0].strip():
            return None
        return ImageContext(row[0][:1500], row[1], source.id, attachment.id, source.jump_url)


# Deliberately conservative: false positives cost a vision call, not invented details.
import re

RECHECK_MARKER = "KUVATARKISTUS"
_DETAIL = re.compile(r"\b(?:montako|kuinka monta|how many|lukumäärä\w*|laske|lue|ocr|tarkista|katso uudelleen|mitä (?:kuvassa )?lukee|what does .* say|minkä värinen|oletko varma|are you sure|ei ole vaan|se on .*kuvassa)\b", re.I)
_UNCERTAIN = re.compile(r"\b(?:en (?:näe|tiedä|pysty|voi varmistaa|ole varma)|ei (?:kerro|riitä|käy ilmi)|cannot tell|not sure|KUVATARKISTUS)\b", re.I)


def recheck_question(question):
    return bool(_DETAIL.search(question))


def recheck_answer(answer):
    return bool(_UNCERTAIN.search(answer))
