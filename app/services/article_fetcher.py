import asyncio
import httpx
import trafilatura

async def fetch_html(url: str, timeout: float = 8.0) -> str:
    """
    Fetches raw HTML for a given URL using a realistic User-Agent.
    Returns empty string on failure.
    """
    if not url:
        return ""
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            }
            response = await client.get(url, headers=headers)
            if response.status_code != 200:
                print(f"⚠️ HTML fetch failed for {url}: status {response.status_code}")
                return ""
            return response.text
    except Exception as e:
        print(f"⚠️ HTML fetch failed for {url}: {e}")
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
