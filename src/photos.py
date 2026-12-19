"""Publisher photos for the daily email. No model or image API credentials needed."""
from __future__ import annotations

import base64
import logging
from io import BytesIO
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
from PIL import Image

from src.collect import UA

log = logging.getLogger(__name__)
MAX_BYTES = 2_000_000
CDNS = {
    "cdn.mos.cms.futurecdn.net", "media.wired.com", "cdn.arstechnica.net",
    "res.infoq.com", "cdn-uploads.huggingface.co", "wp.technologyreview.com",
    "github.blog", "images.ctfassets.net", "i0.wp.com", "arstechnica.com",
}


def _allowed(url: str, hosts: set[str]) -> bool:
    try:
        page = urlsplit(url)
        return (page.scheme == "https" and page.hostname in hosts
                and page.port in (443, None) and page.username is None)
    except ValueError:
        return False


def _read(url: str, kind: str, limit: int) -> bytes:
    with requests.get(url, headers=UA, timeout=5, allow_redirects=False, stream=True) as response:
        if response.status_code != 200 or not response.headers.get("Content-Type", "").lower().startswith(kind):
            return b""
        return response.raw.read(limit, decode_content=True)


def _candidates(story: dict, publishers: set[str]):
    if story.get("image"):
        yield story["image"]
    url = story.get("url")
    if not url or not _allowed(url, publishers):
        return
    head = BeautifulSoup(_read(url, "text/html", 256000), "html.parser")
    for selector in ('meta[property="og:image"]', 'meta[name="twitter:image"]'):
        tag = head.select_one(selector)
        if tag and tag.get("content", "").strip():
            yield urljoin(url, tag["content"].strip())


def _photo(story: dict, publishers: set[str], used: set[str]) -> tuple[str, bytes] | None:
    tried = set()
    for url in _candidates(story, publishers):
        if url in tried or url in used or not _allowed(url, publishers | CDNS):
            continue
        tried.add(url)
        path = urlsplit(url).path.lower()
        if any(word in path for word in ("/logo/", "favicon", "tracking-pixel")):
            continue
        try:
            data = _read(url, "image/", MAX_BYTES + 1)
            if not data or len(data) > MAX_BYTES:
                continue
            with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as pic:
                if pic.width < 400 or pic.height < 180 or pic.width * pic.height > 16000000:
                    continue
                mime = Image.MIME[pic.format]
                pic.load()
                if pic.format == "WEBP":
                    # Send JPEG for mail readers without WebP support.
                    converted = BytesIO()
                    pic.convert("RGB").save(converted, format="JPEG", quality=86)
                    mime, data = "image/jpeg", converted.getvalue()
                    if len(data) > MAX_BYTES:
                        continue
            used.add(url)
            return mime, data
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            continue
    return None


def prepare(brief: dict, publishers: set[str], *, preview: bool) -> dict[str, tuple[str, bytes]]:
    """Use data URLs for offline previews and Content-IDs for MIME messages."""
    attachments = {}
    used = set()
    for index, section in enumerate(brief["sections"]):
        story = section["items"][0]
        try:
            photo = _photo(story, publishers, used)
        except Exception as exc:
            log.debug("Photo lookup failed: %s", exc)
            photo = None
        story["image"] = ""
        if photo:
            mime, data = photo
            if preview:
                story["image"] = f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
            else:
                cid = f"feature-{index}@hookbrief"
                story["image"] = f"cid:{cid}"
                attachments[cid] = photo
    log.info("Publisher photos loaded for %d/%d features", len(used), len(brief["sections"]))
    return attachments
