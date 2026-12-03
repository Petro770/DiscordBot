"""SQLite index of attachment fingerprints and channel history progress."""

from contextlib import closing
from dataclasses import dataclass
from heapq import nsmallest
from pathlib import Path
import sqlite3
from typing import BinaryIO, Optional

import imagehash
from PIL import Image, ImageOps

from core.logging import log

VISUAL_MATCH_THRESHOLD = 90.0
PHASH_WEIGHT = 0.7


@dataclass(frozen=True)
class Fingerprint:
    sha256: bytes
    phash: bytes | None = None
    color_grid: bytes | None = None
    width: Optional[int] = None
    height: Optional[int] = None


def fingerprint(file: BinaryIO, digest: bytes) -> Fingerprint:
    """Read a static image, preserving the exact hash for all file types."""
    try:
        with Image.open(file) as image:
            if getattr(image, "is_animated", False):
                return Fingerprint(digest)
            # Apply EXIF orientation and use a fixed background for transparency.
            oriented = ImageOps.exif_transpose(image).convert("RGBA")
            rgb = Image.new("RGB", oriented.size, "white")
            rgb.paste(oriented, mask=oriented.getchannel("A"))
            phash = bytes.fromhex(str(imagehash.phash(rgb)))
            grid = rgb.resize((4, 4), Image.Resampling.BOX).tobytes()
            return Fingerprint(digest, phash, grid, *rgb.size)
    except (OSError, ValueError, Image.DecompressionBombError):
        return Fingerprint(digest)


@dataclass(frozen=True)
class Match:
    message_id: int
    exact: bool
    bit_distance: int = 0
    color_distance: float = 0

    @property
    def similarity(self) -> float:
        if self.exact:
            return 100.0
        hash_difference = self.bit_distance / 64
        color_difference = self.color_distance / 255
        return 100 * (1 - PHASH_WEIGHT * hash_difference - (1 - PHASH_WEIGHT) * color_difference)


@dataclass(frozen=True)
class RepostStats:
    first_message_id: int
    author_count: int
    channel_count: int
    unknown_authors: int


@dataclass(frozen=True)
class HistoryImage:
    sha256: bytes
    description: str
    previous: bool
    sources: list[tuple[int, int]]


@dataclass(frozen=True)
class ImageHistorySample:
    described_count: int
    unique_count: int
    keyword_count: int
    keyword_hits: list[HistoryImage]
    other_images: list[HistoryImage]


class AttachmentIndex:
    def __init__(self, path: Path):
        self.path = path

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS attachments (
                    channel_id INTEGER NOT NULL,
                    attachment_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL,
                    filename TEXT NOT NULL,
                    sha256 BLOB NOT NULL,
                    phash BLOB,
                    color_grid BLOB,
                    width INTEGER,
                    height INTEGER,
                    PRIMARY KEY (channel_id, attachment_id)
                );
                CREATE INDEX IF NOT EXISTS attachments_by_hash
                    ON attachments (channel_id, sha256, message_id);
                CREATE TABLE IF NOT EXISTS attachment_message_authors (
                    channel_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL,
                    author_id INTEGER NOT NULL,
                    is_bot INTEGER NOT NULL,
                    PRIMARY KEY (channel_id, message_id)
                );
                CREATE TABLE IF NOT EXISTS image_interpretations (
                    sha256 BLOB PRIMARY KEY NOT NULL,
                    description TEXT NOT NULL,
                    model TEXT NOT NULL,
                    interpreted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS image_history_last_reply (
                    channel_id INTEGER NOT NULL,
                    author_id INTEGER NOT NULL,
                    sha256 BLOB NOT NULL,
                    reply_id INTEGER NOT NULL,
                    PRIMARY KEY (channel_id, author_id)
                );
                CREATE TABLE IF NOT EXISTS history_progress (
                    channel_id INTEGER PRIMARY KEY,
                    message_id INTEGER NOT NULL
                );
            """)

    def next_image_to_interpret(
        self, channels: frozenset[int], after_row: int
    ) -> tuple[int, int, int, int, bytes] | None:
        placeholders = ", ".join("?" for _ in channels)
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db:
            return db.execute(f"""
                SELECT a.rowid, a.channel_id, a.message_id, a.attachment_id, a.sha256
                FROM attachments AS a
                WHERE a.rowid > ? AND a.channel_id IN ({placeholders})
                  AND a.phash IS NOT NULL
                  AND NOT EXISTS (
                      SELECT 1 FROM image_interpretations AS i WHERE i.sha256 = a.sha256
                  )
                ORDER BY a.rowid
                LIMIT 1
            """, (after_row, *sorted(channels))).fetchone()

    def image_history_sample(
        self, channel_id: int, author_id: int, terms: tuple[str, ...] = (), *, limit: int = 8,
    ) -> ImageHistorySample:
        search_terms = {term.casefold() for term in terms}
        meme_search = bool(search_terms.intersection({"meem", "meemi", "meemit", "meemejä", "meme", "memes"}))
        if meme_search:
            search_terms.update(("meem", "meme"))

        def relevance(description, filename):
            text = f"{description}\n{filename}".casefold()
            if any(term in text for term in search_terms):
                return 2
            # These cues only prioritize candidates for the model to evaluate.
            if meme_search and any(cue in text for cue in ("vitsi", "humoris", "huumor", "kuvatekst", "pilakuv", "sarjakuv")):
                return 1
            return 0

        with closing(sqlite3.connect(self.path, timeout=10.0)) as db:
            db.create_function("image_relevance", 2, relevance, deterministic=True)
            rows = db.execute("""
                WITH scoped AS (
                    SELECT a.sha256, a.message_id, a.attachment_id,
                           CASE WHEN :filtered THEN image_relevance(i.description, a.filename) ELSE 0 END AS score
                    FROM attachments AS a
                    JOIN attachment_message_authors AS m USING (channel_id, message_id)
                    JOIN image_interpretations AS i USING (sha256)
                    WHERE a.channel_id = :channel AND (:author = 0 OR m.author_id = :author) AND a.phash IS NOT NULL
                ), stats AS (
                    SELECT COUNT(*) AS total, COUNT(DISTINCT sha256) AS unique_count, SUM(score = 2) AS keyword_count
                    FROM scoped
                ), images AS (
                    SELECT sha256, score = 2 AS hit, MAX(score) AS best_score
                    FROM scoped GROUP BY sha256, (score = 2)
                ), ranked AS (
                    SELECT images.sha256, hit, last.sha256 IS NOT NULL AS previous,
                           ROW_NUMBER() OVER (PARTITION BY hit
                               ORDER BY (last.sha256 IS NOT NULL), best_score DESC, RANDOM()) AS position
                    FROM images LEFT JOIN image_history_last_reply AS last
                      ON last.channel_id = :channel AND last.author_id = :author AND last.sha256 = images.sha256
                )
                SELECT stats.total, stats.unique_count, stats.keyword_count, r.hit, r.previous, r.sha256,
                       i.description, s.message_id, s.attachment_id
                FROM ranked AS r
                JOIN scoped AS s ON s.sha256 = r.sha256 AND (s.score = 2) = r.hit
                JOIN image_interpretations AS i ON i.sha256 = r.sha256
                CROSS JOIN stats
                WHERE r.position <= :limit OR r.previous
                ORDER BY r.previous, r.position, r.sha256, s.score DESC, s.message_id, s.attachment_id
            """, {"filtered": bool(search_terms), "channel": channel_id, "author": author_id, "limit": limit})
            hits, others = {}, {}
            total = unique_count = keyword_count = 0
            for total, unique_count, keyword_count, hit, previous, digest, description, message_id, attachment_id in rows:
                group = hits if hit else others
                if digest not in group:
                    group[digest] = HistoryImage(digest, description, bool(previous), [])
                group[digest].sources.append((message_id, attachment_id))
        return ImageHistorySample(total, unique_count, keyword_count, list(hits.values()), list(others.values()))

    def record_image_reply(self, channel_id: int, author_id: int, sha256: bytes, reply_id: int) -> None:
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db, db:
            db.execute("""
                INSERT INTO image_history_last_reply (channel_id, author_id, sha256, reply_id)
                VALUES (?, ?, ?, ?)
                ON CONFLICT (channel_id, author_id) DO UPDATE SET sha256 = excluded.sha256, reply_id = excluded.reply_id
                WHERE excluded.reply_id > image_history_last_reply.reply_id
            """, (channel_id, author_id, sha256, reply_id))

    def sample_user_images(
        self, channel_id: int, author_id: int, terms: tuple[str, ...] = (),
    ) -> list[tuple[int, int, str]]:
        sample = self.image_history_sample(channel_id, author_id, terms, limit=5)
        images = sample.keyword_hits if terms else sample.other_images
        return [(*image.sources[0], image.description) for image in images[:5]]

    def save_image_interpretation(self, sha256: bytes, description: str, model: str) -> None:
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db, db:
            db.execute("""
                INSERT INTO image_interpretations (sha256, description, model)
                VALUES (?, ?, ?) ON CONFLICT (sha256) DO NOTHING
            """, (sha256, description, model))

    def image_context(self, channel_id: int, message_id: int, attachment_id: int):
        """Return the exact attachment's stored interpretation, never a similar image."""
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db:
            return db.execute("""
                SELECT i.description, i.model
                FROM attachments a JOIN image_interpretations i ON i.sha256 = a.sha256
                WHERE a.channel_id = ? AND a.message_id = ? AND a.attachment_id = ?
            """, (channel_id, message_id, attachment_id)).fetchone()

    def contains(self, channel_id: int, attachment_id: int) -> bool:
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db:
            return db.execute(
                "SELECT 1 FROM attachments WHERE channel_id = ? AND attachment_id = ?",
                (channel_id, attachment_id),
            ).fetchone() is not None

    def save(self, channel_id: int, message_id: int, attachment_id: int,
             filename: str, image: Fingerprint) -> bool:
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db, db:
            result = db.execute("""
                INSERT INTO attachments
                    (channel_id, attachment_id, message_id, filename,
                     sha256, phash, color_grid, width, height)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (channel_id, attachment_id) DO NOTHING
            """, (channel_id, attachment_id, message_id, filename, image.sha256,
                  image.phash, image.color_grid, image.width, image.height))
            return result.rowcount == 1

    def save_message_author(self, channel_id: int, message_id: int, author_id: int,
                            is_bot: bool) -> None:
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db, db:
            db.execute("""
                INSERT INTO attachment_message_authors (channel_id, message_id, author_id, is_bot)
                VALUES (?, ?, ?, ?)
                ON CONFLICT (channel_id, message_id) DO NOTHING
            """, (channel_id, message_id, author_id, is_bot))

    def exact_repost_stats(
        self, channel_id: int, message_id: int, author_id: int, sha256: bytes
    ) -> RepostStats | None:
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db:
            row = db.execute("""
                SELECT MIN(att.message_id),
                       COUNT(DISTINCT CASE WHEN authors.author_id = :author THEN att.message_id END),
                       COUNT(DISTINCT att.message_id),
                       COUNT(DISTINCT CASE WHEN authors.author_id IS NULL THEN att.message_id END)
                FROM attachments AS att
                LEFT JOIN attachment_message_authors AS authors
                    ON authors.channel_id = att.channel_id AND authors.message_id = att.message_id
                WHERE att.channel_id = :channel AND att.sha256 = :sha256
                    AND att.message_id <= :message
                HAVING MIN(att.message_id) < :message
            """, {"channel": channel_id, "message": message_id, "author": author_id,
                  "sha256": sha256}).fetchone()
        return RepostStats(*row) if row else None

    def repost_ranks(
        self, author_id: int, hashes: list[bytes]
    ) -> tuple[Optional[int], dict[bytes, int]]:
        """Rank known authors across channels and per exact attachment hash."""
        placeholders = ", ".join("?" for _ in hashes)
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db:
            rows = db.execute(f"""
                WITH reposts AS (
                    SELECT DISTINCT authors.author_id, current.message_id, current.sha256
                    FROM attachment_message_authors AS authors
                    JOIN attachments AS current
                        ON current.channel_id = authors.channel_id
                        AND current.message_id = authors.message_id
                    WHERE authors.is_bot = 0
                      AND EXISTS (
                          SELECT 1 FROM attachments AS earlier
                          WHERE earlier.channel_id = current.channel_id
                            AND earlier.sha256 = current.sha256
                            AND earlier.message_id < current.message_id
                      )
                ), totals AS (
                    SELECT author_id, NULL AS sha256, COUNT(DISTINCT message_id) AS total
                    FROM reposts
                    GROUP BY author_id
                    UNION ALL
                    SELECT author_id, sha256, COUNT(*) AS total
                    FROM reposts
                    WHERE sha256 IN ({placeholders})
                    GROUP BY author_id, sha256
                ), ranks AS (
                    SELECT author_id, sha256,
                           RANK() OVER (PARTITION BY sha256 ORDER BY total DESC) AS position
                    FROM totals
                )
                SELECT sha256, position FROM ranks WHERE author_id = ?
            """, (*hashes, author_id)).fetchall()
        global_rank = next((rank for digest, rank in rows if digest is None), None)
        content_ranks = {digest: rank for digest, rank in rows if digest is not None}
        return global_rank, content_ranks

    def repost_summary(self, channel_id: int) -> tuple[dict[int, int], list[int]]:
        """Group known reposts by author and return message IDs without an author."""
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db:
            rows = db.execute("""
                WITH reposts AS (
                    SELECT DISTINCT current.message_id, authors.author_id, authors.is_bot
                    FROM attachments AS current
                    LEFT JOIN attachment_message_authors AS authors
                        ON authors.channel_id = current.channel_id
                        AND authors.message_id = current.message_id
                    WHERE current.channel_id = ?
                      AND EXISTS (
                          SELECT 1 FROM attachments AS earlier
                          WHERE earlier.channel_id = current.channel_id
                            AND earlier.sha256 = current.sha256
                            AND earlier.message_id < current.message_id
                      )
                )
                SELECT author_id,
                       CASE WHEN author_id IS NULL THEN message_id END AS unknown_message_id,
                       COUNT(*)
                FROM reposts
                WHERE is_bot IS NOT 1
                GROUP BY author_id, unknown_message_id
                ORDER BY unknown_message_id
            """, (channel_id,)).fetchall()
        counts = {author_id: count for author_id, _, count in rows if author_id is not None}
        unknown = [message_id for author_id, message_id, _ in rows if author_id is None]
        return counts, unknown

    def repost_examples(
        self, channel_id: int, author_ids: list[int],
    ) -> dict[int, list[tuple[int, int]]]:
        """Return the two most repeated first messages and their counts per author."""
        if not author_ids:
            return {}
        placeholders = ", ".join("?" for _ in author_ids)
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db:
            rows = db.execute(f"""
                WITH reposts AS (
                    SELECT authors.author_id, current.message_id,
                           (
                               SELECT MIN(earlier.message_id)
                               FROM attachments AS earlier
                               WHERE earlier.channel_id = current.channel_id
                                 AND earlier.sha256 = current.sha256
                                 AND earlier.message_id < current.message_id
                           ) AS original_id
                    FROM attachments AS current
                    JOIN attachment_message_authors AS authors
                      ON authors.channel_id = current.channel_id
                     AND authors.message_id = current.message_id
                    WHERE current.channel_id = ?
                      AND authors.author_id IN ({placeholders})
                      AND authors.is_bot = 0
                ), totals AS (
                    SELECT author_id, original_id, COUNT(DISTINCT message_id) AS repost_count
                    FROM reposts
                    WHERE original_id IS NOT NULL
                    GROUP BY author_id, original_id
                ), ranked AS (
                    SELECT author_id, original_id, repost_count,
                           ROW_NUMBER() OVER (
                               PARTITION BY author_id ORDER BY repost_count DESC, original_id
                           ) AS example_rank
                    FROM totals
                )
                SELECT author_id, original_id, repost_count
                FROM ranked
                WHERE example_rank <= 2
                ORDER BY author_id, example_rank
            """, (channel_id, *author_ids)).fetchall()
        examples: dict[int, list[tuple[int, int]]] = {}
        for author_id, original_id, repost_count in rows:
            examples.setdefault(author_id, []).append((original_id, repost_count))
        return examples

    def history_position(self, channel_id: int) -> Optional[int]:
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db:
            row = db.execute(
                "SELECT message_id FROM history_progress WHERE channel_id = ?",
                (channel_id,),
            ).fetchone()
            return row[0] if row else None

    def advance_history(self, channel_id: int, message_id: int) -> None:
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db, db:
            db.execute("""
                INSERT INTO history_progress (channel_id, message_id) VALUES (?, ?)
                ON CONFLICT (channel_id) DO UPDATE SET
                    message_id = MAX(history_progress.message_id, excluded.message_id)
            """, (channel_id, message_id))

    def find(
        self, channel_id: int, image: Fingerprint, *,
        before_message_id: Optional[int] = None, limit: int = 10,
        visual_threshold: float = VISUAL_MATCH_THRESHOLD,
    ) -> list[Match]:
        params = {
            "channel_id": channel_id,
            "sha256": image.sha256,
            "before": before_message_id,
            "limit": limit,
        }
        earlier_only = "AND message_id < :before" if before_message_id is not None else ""
        with closing(sqlite3.connect(self.path, timeout=10.0)) as db:
            exact = [
                Match(message_id, exact=True)
                for message_id, in db.execute(f"""
                    SELECT DISTINCT message_id FROM attachments
                    WHERE channel_id = :channel_id AND sha256 = :sha256 {earlier_only}
                    ORDER BY message_id DESC LIMIT :limit
                """, params)
            ]
            if image.phash is None or image.color_grid is None or len(exact) == limit:
                return exact

            rows = db.execute(f"""
                SELECT message_id, phash, color_grid FROM attachments
                WHERE channel_id = :channel_id AND phash IS NOT NULL AND sha256 != :sha256
                {earlier_only}
            """, params)
            target_hash = int.from_bytes(image.phash, "big")
            exact_ids = {match.message_id for match in exact}
            best_by_message: dict[int, Match] = {}
            best_candidate: Match | None = None
            compared = 0
            for message_id, phash, grid in rows:
                if message_id in exact_ids:
                    continue
                distance = (target_hash ^ int.from_bytes(phash, "big")).bit_count()
                color_distance = sum(abs(a - b) for a, b in zip(image.color_grid, grid)) / len(grid)
                candidate = Match(message_id, False, distance, color_distance)
                score = candidate.similarity
                compared += 1
                if best_candidate is None or score > best_candidate.similarity:
                    best_candidate = candidate
                if score < visual_threshold:
                    continue
                previous = best_by_message.get(message_id)
                if previous is None or score > previous.similarity:
                    best_by_message[message_id] = candidate

            log.info(
                "Kuvavertailu: kanava=%s, ehdokkaita=%d, raja=%.1f%%, osumaviestejä=%d",
                channel_id, compared, visual_threshold, len(best_by_message),
            )
            if best_candidate is not None:
                log.info(
                    "Kuvavertailu: kanava=%s, paras viesti=%s, pisteet=%.2f%%, "
                    "pHash-etäisyys=%d/64, väriero=%.2f/255",
                    channel_id, best_candidate.message_id, best_candidate.similarity,
                    best_candidate.bit_distance, best_candidate.color_distance,
                )

            similar = nsmallest(
                limit - len(exact), best_by_message.values(),
                key=lambda match: (-match.similarity, -match.message_id),
            )
            return exact + similar
