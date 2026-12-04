"""Public product previews for Temu share and product links."""

import asyncio
import re
from urllib.parse import parse_qs, urljoin, urlsplit

import aiohttp

from scrapers.aliexpress import ProductMetadata
from scrapers.temu_card import read_public_card


_PRODUCT_HOSTS = {"temu.com", "www.temu.com", "eu.temu.com", "m.temu.com"}
_IMAGE_HOSTS = {"img.kwcdn.com", "img-eu.kwcdn.com"}
_SHARE_HOST = "share.temu.com"
_REDIRECTS = {301, 302, 303, 307, 308}
_ID = re.compile(r"[0-9]{1,20}")
_SHARE_PATH = re.compile(r"/([A-Za-z0-9]{5,32})/?")
_SLUG = re.compile(r"/(?:[a-zA-Z]{2}(?:-[a-zA-Z]{2})?/)?[^/]+-g-([0-9]{1,20})\.html/?")
_GOODS_PATH = re.compile(r"/(?:[a-zA-Z]{2}(?:-[a-zA-Z]{2})?/)?goods\.html/?")
_PAGE_LIMIT = 512 * 1024


def _parsed(url):
    if any(ord(c) < 33 or ord(c) == 127 for c in url) or "\\" in url:
        return None
    try:
        return urlsplit(url)
    except ValueError:
        return None


def _goods_id(parsed):
    if _GOODS_PATH.fullmatch(parsed.path):
        values = parse_qs(parsed.query).get("goods_id", [])
        return values[0] if len(values) == 1 and _ID.fullmatch(values[0]) else None
    slug = _SLUG.fullmatch(parsed.path)
    return slug.group(1) if slug else None


def product_url(url: str) -> str | None:
    url = url.rstrip(").,!?]*_~|`")
    if len(url) > 4096:
        return None
    parsed = _parsed(url)
    if not parsed or parsed.scheme not in {"https", "http"}:
        return None
    host = parsed.netloc.lower()
    if host == _SHARE_HOST:
        match = _SHARE_PATH.fullmatch(parsed.path)
        return f"https://{_SHARE_HOST}/{match[1]}" if match else None
    if host in _PRODUCT_HOSTS and (gid := _goods_id(parsed)):
        return f"https://www.temu.com/goods.html?goods_id={gid}"
    return None


def image_url(url: str) -> str | None:
    if url.startswith("//"):
        url = "https:" + url
    if len(url) > 2048:
        return None
    parsed = _parsed(url)
    if (parsed and parsed.scheme == "https" and parsed.netloc.lower() in _IMAGE_HOSTS
        and parsed.path.startswith(("/product/", "/goods-detail-img/"))
        and re.search(r"\.(?:png|jpe?g|webp)$", parsed.path, re.IGNORECASE)):
        return url
    return None


async def _resolve_share(session, url, preview):
    async with session.get(url, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=4)) as response:
        location = response.headers.get("Location")
        if response.status not in _REDIRECTS or not location:
            return None
        target = _parsed(urljoin(url, location))
        if not (target and target.scheme == "https" and target.netloc.lower() in _PRODUCT_HOSTS):
            return None
        gid = _goods_id(target)
        if not gid:
            return None
        # Only trust hints on the share service's response, never the Discord link's query.
        hints = parse_qs(target.query)
        for field, key in (("thumb_url", "image"), ("share_img", "card_url")):
            for candidate in hints.get(field, []):
                if image := image_url(candidate):
                    preview[key] = image
                    break
        return f"https://www.temu.com/goods.html?goods_id={gid}"


async def _product_page(session, url):
    # Preserve the product ID across local redirects; do not follow a login/promo page.
    gid = _goods_id(urlsplit(url))
    for _ in range(3):
        async with session.get(url, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=4)) as response:
            if response.status in _REDIRECTS:
                location = response.headers.get("Location")
                target_url = urljoin(url, location) if location else ""
                target = _parsed(target_url)
                if not (target and target.scheme == "https" and target.netloc.lower() in _PRODUCT_HOSTS
                        and _goods_id(target) == gid):
                    return {}
                # Carry only the verified path and product ID, not arbitrary redirect parameters.
                url = f"https://{target.netloc}{target.path}"
                if _GOODS_PATH.fullmatch(target.path):
                    url += f"?goods_id={gid}"
                continue
            if response.status != 200 or response.content_type != "text/html":
                return {}
            try:
                html = await response.content.readexactly(_PAGE_LIMIT)
            except asyncio.IncompleteReadError as exc:
                html = exc.partial
            metadata = ProductMetadata()
            metadata.feed(html.decode("utf-8", errors="replace"))
            metadata.close()
            fields = metadata.fields
            canonical = fields.get("og:url")
            if canonical and product_url(urljoin(url, canonical)) != f"https://www.temu.com/goods.html?goods_id={gid}":
                return {}
            title = fields.get("og:title", "")
            if re.search(r"\b(?:sign in|log ?in|register|kirjaudu|rekisteröidy)\b", title, re.I):
                return {}
            result = {}
            for key in ("image", "og:image:secure_url", "og:image", "twitter:image"):
                if image := image_url(fields.get(key, "")):
                    result["image"] = image
                    break
            if result or canonical or fields.get("og:type", "").lower() in {"product", "product.item"}:
                if title and title.casefold().strip() != "temu":
                    result["title"] = title
                    description = fields.get("og:description") or fields.get("description")
                    if description and description != title:
                        result["description"] = description
            return result
    return {}


async def fetch_product_preview(session: aiohttp.ClientSession, url: str, *, include_details: bool = True) -> dict[str, str]:
    url = product_url(url)
    if not url:
        return {}
    preview = {}
    try:
        if urlsplit(url).netloc == _SHARE_HOST:
            url = await _resolve_share(session, url, preview)
            if not url:
                return {}
        if include_details or not (preview.get("image") or preview.get("card_url")):
            fields = await asyncio.wait_for(_product_page(session, url), timeout=5)
            for key, value in fields.items():
                if include_details or key == "image":
                    preview.setdefault(key, value)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        pass
    if card := preview.get("card_url"):
        preview.setdefault("image", card)
        if include_details:
            preview.update(await read_public_card(session, card))
    return preview
