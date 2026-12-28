import asyncio
import html as html_lib
import re
from urllib.parse import urljoin

import trafilatura

from app.services import safe_http

MAX_HTML_BYTES = 3 * 1024 * 1024

async def fetch_html(url: str, timeout: float = 8.0) -> str:
    """
    Fetches raw HTML for a given URL using a realistic User-Agent.
    Returns empty string on failure.
    """
    if not url:
        return ""
    try:
        page = await safe_http.download(url, max_bytes=MAX_HTML_BYTES, timeout=timeout, truncate=True)
        if page.status != 200:
            print(f"⚠️ HTML fetch failed for {url}: status {page.status}")
            return ""
        return page.text
    except Exception as e:
        print(f"⚠️ HTML fetch failed for {url}: {e!r}")
        return ""


async def fetch_full_article(url: str, timeout: float = 8.0, html_content: str = None) -> str:
    """
    Fetches the article at `url` (or uses provided HTML) and extracts clean body text.
    Returns "" on any failure (timeout, non-200, extraction failure,
    paywalled/JS-only pages trafilatura can't parse) — NEVER raises,
    since this must not break the pipeline if one article fails.
    Truncates to ~4000 chars to keep LLM prompt size reasonable.
    """
    if not html_content:
        html_content = await fetch_html(url, timeout)
        
    if not html_content:
        return ""
        
    try:
        # Run trafilatura extraction in a separate thread so it doesn't block the event loop
        extracted_text = await asyncio.to_thread(trafilatura.extract, html_content)
        
        if extracted_text:
            return extracted_text[:4000]
        else:
            return ""
            
    except Exception as e:
        print(f"⚠️ Full-article extraction failed for {url}: {e}")
        return ""


_META_RE = re.compile(r"<meta\b[^>]*>", re.I)
_ATTR_RE = re.compile(r"""([a-zA-Z:_-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")


def _meta_tags(html_content: str) -> dict[str, str]:
    """name/property -> content, first one wins. Attribute order does not matter."""
    found: dict[str, str] = {}
    for tag in _META_RE.findall(html_content[:300_000]):
        attrs = {m.group(1).lower(): m.group(2) if m.group(2) is not None else m.group(3)
                 for m in _ATTR_RE.finditer(tag)}
        key = (attrs.get("property") or attrs.get("name") or "").lower()
        value = attrs.get("content")
        if key and value and key not in found:
            found[key] = html_lib.unescape(value).strip()
    return found


_YOUTUBE_ID_RE = re.compile(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|embed/)|youtu\.be/)([\w-]{11})")


def extract_image(html_content: str, page_url: str = "") -> str:
    """The article's share image (og:image, then twitter:image). "" if none."""
    # YouTube pages often fail to load for bots, but every video has a thumbnail.
    video = _YOUTUBE_ID_RE.search(page_url or "")
    if video:
        return f"https://i.ytimg.com/vi/{video.group(1)}/hqdefault.jpg"
    if not html_content:
        return ""
    meta = _meta_tags(html_content)
    for key in ("og:image:secure_url", "og:image", "og:image:url", "twitter:image", "twitter:image:src"):
        url = meta.get(key, "")
        if url:
            url = urljoin(page_url, url) if page_url else url
            if url.startswith("http"):
                return url
    return ""


def extract_summary(html_content: str) -> str:
    """og:description / meta description, for pages trafilatura cannot read."""
    if not html_content:
        return ""
    meta = _meta_tags(html_content)
    return meta.get("og:description") or meta.get("description") or meta.get("twitter:description") or ""
