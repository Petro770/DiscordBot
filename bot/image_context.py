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
