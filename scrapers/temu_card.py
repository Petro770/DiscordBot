"""Read unambiguous amounts and ratings printed on a public Temu share card."""

import asyncio
from io import BytesIO
import os
from pathlib import Path
import re
import shutil
import subprocess
from threading import BoundedSemaphore

import aiohttp
from PIL import Image, ImageOps


_MAX_BYTES = 4 * 1024 * 1024
_MAX_PIXELS = 8_000_000
_OCR_SLOTS = BoundedSemaphore(2)
_AMOUNT = r"(?<![\d.,])(\d{1,3}(?: \d{3})+[.,]\d{2}|\d{1,6}[.,]\d{2})(?![\d.,])"
_CURRENCY = r"(?:€|\bEUR\b)"
_PRICE = re.compile(_CURRENCY + r"\s*" + _AMOUNT + "|" + _AMOUNT + r"\s*" + _CURRENCY, re.I)
_COUNT = r"\d{1,6}(?:[.,]\d{1,3})?(?:\s*(?:t\.?|k|milj\.?|m))?\s*\+?"
_RATING = re.compile(
    r"(?<![\d.,])([0-4][.,]\d|5[.,]0)(?![\d.,])\s*"
    r"(?:[★⭐]\s*(?:\((" + _COUNT + r")\))?|\((" + _COUNT + r")\))", re.I
)


def card_fields(text: str) -> dict[str, str]:
    text = " ".join(text.split())
    prices = {(a or b).replace(".", ",") for a, b in _PRICE.findall(text)}
    fields = {}
    if len(prices) == 1:
        fields["card_price"] = prices.pop() + " €"
    ratings = set()
    for score, first, second in _RATING.findall(text):
        count = (first or second).strip()
        rating = score.replace(".", ",") + " ★"
        ratings.add(f"{rating} ({count})" if count else rating)
    if len(ratings) == 1:
        fields["card_rating"] = ratings.pop()
    return fields


def _read_card(data: bytes) -> dict[str, str]:
    if not _OCR_SLOTS.acquire(blocking=False):
        return {}
    try:
        with Image.open(BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as image:
            if image.width * image.height > _MAX_PIXELS or getattr(image, "is_animated", False):
                return {}
            image.thumbnail((2200, 2200))
            gray = ImageOps.grayscale(image)
            if max(gray.size) < 1100:
                gray = gray.resize((gray.width * 2, gray.height * 2), Image.Resampling.LANCZOS)
            buffer = BytesIO()
            gray.save(buffer, "PNG")

        executable = shutil.which("tesseract")
        if executable:
            command = [executable, "stdin", "stdout", "-l", "eng", "--psm", "11"]
        elif os.name == "nt":
            powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
            command = [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-File",
                       str(Path(__file__).with_name("temu_card_ocr.ps1"))]
        else:
            return {}
        result = subprocess.run(
            command, input=buffer.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=7, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False,
        )
        return card_fields(result.stdout.decode("utf-8", errors="replace")) if result.returncode == 0 else {}
    except (OSError, ValueError, subprocess.SubprocessError, Image.DecompressionBombError):
        return {}
    finally:
        _OCR_SLOTS.release()


async def read_public_card(session, card_url: str) -> dict[str, str]:
    # The caller supplies the CDN URL validated from Temu's own share redirect.
    try:
        async with session.get(card_url, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=4)) as response:
            if response.status != 200 or response.content_type not in {"image/jpeg", "image/png", "image/webp"}:
                return {}
            if response.content_length is not None and response.content_length > _MAX_BYTES:
                return {}
            try:
                await response.content.readexactly(_MAX_BYTES + 1)
                return {}
            except asyncio.IncompleteReadError as exc:
                data = exc.partial
        return await asyncio.to_thread(_read_card, data)
    except (aiohttp.ClientError, asyncio.TimeoutError):
        return {}
