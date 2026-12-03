"""Instagram-videoiden ja kuvien lataus instaloaderilla."""
import os
import re
import asyncio
import tempfile
import shutil
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import instaloader
import yt_dlp
from yt_dlp.utils import DownloadError
from PIL import Image

from core.logging import log
from core.models import VideoInfo, NonRetryableError
from downloaders.base import finalize


DISCORD_FILE_LIMIT = 25 * 1024 * 1024  # 25 MB

# Yleinen selainprofiili – auttaa 401-virheisiin
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


# ============================================================
# URL-TUNNISTUS
# ============================================================

INSTAGRAM_PATTERNS = [
    r"https?://(?:www\.)?instagram\.com/reel/([A-Za-z0-9_-]+)",
    r"https?://(?:www\.)?instagram\.com/p/([A-Za-z0-9_-]+)",
    r"https?://(?:www\.)?instagram\.com/tv/([A-Za-z0-9_-]+)",
    r"https?://(?:www\.)?instagram\.com/reels/([A-Za-z0-9_-]+)",
]


def is_instagram(url: str) -> bool:
    return "instagram.com/" in url


def extract_shortcode(url: str) -> str | None:
    """Poimi shortcode (esim. Dedz4FutFAq) Instagram-URL:stä."""
    # Etsi path-segmentti joka sisältää validin shortcoden
    for pattern in INSTAGRAM_PATTERNS:
        m = re.search(pattern, url)
        if m:
            return m.group(1)

    # Generinen: instagram.com/{type}/{shortcode}/?...
    m = re.search(r"instagram\.com/(?:reel|reels|p|tv)/([A-Za-z0-9_-]+)", url)
    if m:
        return m.group(1)

    return None
    
# ============================================================
# VIRHETARKISTUS
# ============================================================

IG_NON_RETRYABLE = re.compile(
    r"not found|"
    r"private account|"
    r"this account is private",
    re.IGNORECASE,
)


class _InstagramLoginRequired(NonRetryableError):
    """The media lookup could not proceed anonymously."""


def _check_non_retryable(error: Exception) -> NonRetryableError | None:
    msg = str(error)
    if isinstance(error, instaloader.exceptions.LoginRequiredException) or "login required" in msg.lower():
        return _InstagramLoginRequired(
            message=msg,
            user_facing="⚠️ Instagram vaatii kirjautumisen tämän julkaisun lataamiseen.",
        )
    if re.search(r"forbidden|\b401\b", msg, re.IGNORECASE):
        return NonRetryableError(
            message=msg,
            user_facing="⚠️ Instagram esti botin pyynnön kaikille avoimeen hakuun.",
        )
    if IG_NON_RETRYABLE.search(msg):
        return NonRetryableError(
            message=msg,
            user_facing="⚠️ Instagram-postaus ei ole saatavilla (yksityinen tai poistettu).",
        )
    return None

# ============================================================
# LATAUS
# ============================================================

def _download_sync(shortcode: str, url: str) -> VideoInfo | None:
    """Synchroninen lataus. Palauttaa VideoInfo-objektin."""
    final_path = None
    try:
        with tempfile.TemporaryDirectory(prefix="ig_") as tmpdir:
            dirname_pattern = tmpdir.replace("{", "{{").replace("}", "}}")

            L = instaloader.Instaloader(
                dirname_pattern=dirname_pattern,
                download_pictures=True,           # esikatselukuva
                download_videos=True,             # Lataa video
                download_video_thumbnails=False,  # Ei videon pikkukuvia
                download_geotags=False,           # Ei paikkatietoja
                download_comments=False,          # Ei kommentteja
                save_metadata=False,              # Ei JSON-metadataa
            )

            # Yleinen selainprofiili – auttaa 401-virheisiin
            L.context.user_agent = USER_AGENT

            post = instaloader.Post.from_shortcode(L.context, shortcode)
            L.download_post(post, target=shortcode)

            # --- Metadata ---
            title = post.title or ""
            # owner voi puuttua tai olla None
            owner = getattr(post, 'owner', None)
            # uploader = f"@{post.owner.username}"
            uploader = f"@{owner.username}" if owner and hasattr(owner, 'username') and owner.username else ""
            description = post.caption or ""
            if description == title:
                description = ""

            # Poista kaikki paitsi halutut media-tiedostot
            allowed_ext = (".mp4", ".jpg", ".jpeg", ".png", ".webp")
            for root, _, files in os.walk(tmpdir):
                for name in files:
                    full_path = os.path.join(root, name)
                    if not name.lower().endswith(allowed_ext):
                        os.remove(full_path)

            # Etsi media-tiedostoja
            media_files = []
            for root, _, files in os.walk(tmpdir):
                for name in files:
                    if name.lower().endswith(allowed_ext):
                        media_files.append(os.path.join(root, name))

            if not media_files:
                log.warning("Instagram: Ei mediatiedostoja. Hakemistopuu: %s",
                            [os.path.join(r, f) for r, _, fs in os.walk(tmpdir) for f in fs])
                return None

            # Video ensin, sitten kuva
            videos = [p for p in media_files if p.lower().endswith(".mp4")]
            filepath = max(videos or media_files, key=os.path.getsize)
            filename = os.path.basename(filepath)
            ext = os.path.splitext(filename)[1]
            is_video = ext == ".mp4"

            with tempfile.NamedTemporaryFile(
                prefix=f"ig_{shortcode}_", suffix=ext, delete=False
            ) as output:
                final_path = output.name
            shutil.copyfile(filepath, final_path)

        log.info("✅ Instagram-lataus valmis: %s (%.1f MB)",
                 filename, os.path.getsize(final_path) / (1024 * 1024))

        return VideoInfo(
            filepath=final_path,
            filename=filename,
            title=title,
            uploader=uploader,
            description=description,
            source_url=url,
            is_video=is_video,
        )

    except NonRetryableError:
        if final_path and os.path.exists(final_path):
            os.unlink(final_path)
        raise
    except Exception as e:
        non_retryable = _check_non_retryable(e)
        if non_retryable:
            if final_path and os.path.exists(final_path):
                os.unlink(final_path)
            raise non_retryable from e
        if final_path and os.path.exists(final_path):
            os.unlink(final_path)
        log.error("Instagram: Lataus epäonnistui (shortcode: %s): %s", shortcode, e)
        return None


def _download_reel(shortcode: str, url: str) -> VideoInfo | None:
    with tempfile.TemporaryDirectory(prefix="ig_reel_") as folder:
        output = Path(folder) / f"instagram_{shortcode}.mp4"
        options = {
            "format": "best[ext=mp4]",
            "outtmpl": str(output).replace("%", "%%"),
            "quiet": True,
            "noprogress": True,
            "noplaylist": True,
            "socket_timeout": 20,
            "extractor_retries": 0,
        }
        try:
            with yt_dlp.YoutubeDL(options) as downloader:
                info = downloader.extract_info(
                    f"https://www.instagram.com/reel/{shortcode}/", download=True,
                )
        except DownloadError as error:
            log.warning("Instagram Reel: yt-dlp epäonnistui: %s", error)
            return None
        if not info or not output.is_file() or not output.stat().st_size:
            return None
        return VideoInfo(
            filepath=finalize(str(output), "ig"),
            filename=output.name,
            title=info.get("title") or "",
            uploader=info.get("uploader") or "",
            description=info.get("description") or "",
            source_url=url,
        )


_PREVIEW_PAGE_LIMIT = 2 * 1024 * 1024
_PREVIEW_IMAGE_LIMIT = 8 * 1024 * 1024
_PREVIEW_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _PreviewParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.image = ""

    def handle_starttag(self, tag, attrs):
        if tag == "meta" and not self.image:
            meta = dict(attrs)
            if (meta.get("property") or "").lower() == "og:image":
                self.image = meta.get("content") or ""


def _read_public_preview_resource(url, media_types, limit):
    opener = build_opener(_NoRedirect())
    request = Request(url, headers={"User-Agent": "DiscordBot preview", "Accept": ", ".join(sorted(media_types))})
    with opener.open(request, timeout=15) as response:
        if response.status != 200 or response.headers.get_content_type() not in media_types:
            return b""
        data = response.read(limit + 1)
        return data if len(data) <= limit else b""


def _download_public_preview(shortcode: str) -> VideoInfo | None:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", shortcode):
        return None
    source = f"https://www.instagram.com/p/{shortcode}/"
    try:
        page = _read_public_preview_resource(source, {"text/html"}, _PREVIEW_PAGE_LIMIT)
        parser = _PreviewParser()
        parser.feed(page.decode("utf-8", errors="replace"))
        cdn = urlsplit(parser.image)
        if (
            cdn.scheme != "https" or cdn.username is not None or cdn.password is not None
            or cdn.port not in (None, 443) or not cdn.hostname
            or not cdn.hostname.endswith(".cdninstagram.com")
        ):
            return None
        data = _read_public_preview_resource(
            parser.image, {"image/jpeg", "image/png", "image/webp"}, _PREVIEW_IMAGE_LIMIT,
        )
        with Image.open(BytesIO(data), formats=list(_PREVIEW_FORMATS)) as image:
            if image.width * image.height > 16_000_000:
                return None
            suffix = _PREVIEW_FORMATS[image.format]
            image.verify()
    except (URLError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        log.info("Instagram: Julkinen esikatselu epäonnistui (%s): %s", shortcode, type(error).__name__)
        return None

    with tempfile.NamedTemporaryFile(prefix=f"ig_preview_{shortcode}_", suffix=suffix, delete=False) as output:
        try:
            output.write(data)
        except OSError:
            output.close()
            Path(output.name).unlink(missing_ok=True)
            return None
        return VideoInfo(
            filepath=output.name, filename=f"instagram_{shortcode}_esikatselu{suffix}",
            title="Instagram-esikatselukuva", source_url=source, is_video=False,
        )


async def download_instagram(url: str) -> VideoInfo | None:
    """Lataa Instagram-videon tai kuvan asynkisesti."""
    shortcode = extract_shortcode(url)
    if not shortcode:
        log.warning("Instagram: Ei shortcodetta URL:stä: %s", url[:80])
        return None

    log.info("📱 Instagram-lataus aloitettu: shortcode=%s", shortcode)
    
    try:
        result = None
        if re.search(r"/reels?/", urlsplit(url).path):
            result = await asyncio.to_thread(_download_reel, shortcode, url)
        if result is None:
            result = await asyncio.to_thread(_download_sync, shortcode, url)
        if result:
            log.info("✅ Instagram: %s", result.filename)
        return result
    except _InstagramLoginRequired:
        if re.fullmatch(r"/p/[A-Za-z0-9_-]+/?", urlsplit(url).path):
            preview = await asyncio.to_thread(_download_public_preview, shortcode)
            if preview:
                log.info("Instagram: Käytetään julkista esikatselukuvaa (%s)", shortcode)
                return preview
        log.warning("Instagram: Kirjautuminen vaaditaan (%s)", shortcode)
        raise
    except NonRetryableError as error:
        log.warning("Instagram: Ei saatavilla (%s): %s", shortcode, error)
        raise

