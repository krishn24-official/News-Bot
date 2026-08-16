"""
Wiki/Lore Fetch
───────────────
Pulls a short factual excerpt about a trending entity (e.g. "Thor vs
Doctor Doom" past history) from Fandom, falling back to Wikipedia.
This is used purely as CONTEXT fed into the tweet generator — the LLM
should paraphrase it, never quote it verbatim in the tweet.
"""

import httpx

HEADERS = {"User-Agent": "ai-news-agent-trend-bot/1.0"}


async def _fandom_extract(client: httpx.AsyncClient, query: str) -> str | None:
    try:
        # Cross-wiki search to find which Fandom wiki + page is relevant
        search_resp = await client.get(
            "https://www.fandom.com/api/v1/Search/List",
            params={"query": query, "limit": 1},
        )
        if search_resp.status_code != 200:
            return None

        items = search_resp.json().get("items", [])
        if not items:
            return None

        page_url = items[0].get("url", "")
        title = items[0].get("title", "")
        if not page_url or not title:
            return None

        # Derive the wiki's domain from the result URL, e.g. marvel.fandom.com
        domain = page_url.split("/wiki/")[0]

        extract_resp = await client.get(
            f"{domain}/api.php",
            params={
                "action": "query", "prop": "extracts", "exintro": 1,
                "explaintext": 1, "format": "json", "titles": title,
            },
        )
        if extract_resp.status_code != 200:
            return None

        pages = extract_resp.json().get("query", {}).get("pages", {})
        for page in pages.values():
            extract = page.get("extract", "").strip()
            if extract:
                return extract[:600]

    except Exception as e:
        print(f"⚠️ Fandom lookup failed for '{query}': {e}")

    return None


async def _wikipedia_extract(client: httpx.AsyncClient, query: str) -> str | None:
    try:
        resp = await client.get(
            f"https://en.wikipedia.org/api/rest_v1/page/summary/{query.replace(' ', '_')}"
        )
        if resp.status_code == 200:
            extract = resp.json().get("extract", "").strip()
            if extract:
                return extract[:600]
    except Exception as e:
        print(f"⚠️ Wikipedia lookup failed for '{query}': {e}")
    return None


async def fetch_wiki_context(query: str) -> str:
    """
    Returns a short (<=600 char) factual excerpt about `query`, or ""
    if nothing found. Tries Fandom first (better for anime/comics lore),
    falls back to Wikipedia.
    """
    async with httpx.AsyncClient(timeout=15, headers=HEADERS) as client:
        result = await _fandom_extract(client, query)
        if result:
            return result
        result = await _wikipedia_extract(client, query)
        return result or ""
