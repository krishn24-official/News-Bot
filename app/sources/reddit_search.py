"""
Reddit Theory Search
────────────────────
Read-only search against Reddit's public JSON endpoint (no API key/OAuth
needed for this). Used by the trend deep-dive to pull fan theories and
discussion around a trending entity/topic.

NOTE: Reddit rate-limits unauthenticated JSON requests fairly aggressively.
Keep this to on-demand calls (triggered only when something is actually
trending), not part of the main 3-minute polling loop.
"""

import httpx

HEADERS = {"User-Agent": "ai-news-agent-trend-bot/1.0"}

# Rough per-category subreddit hints — extend as you like.
CATEGORY_SUBREDDITS = {
    "Anime":    ["anime", "manga"],
    "Manga":    ["manga"],
    "Movies":   ["marvelstudios", "comicbooks", "movies", "boxoffice"],
    "TV Shows": ["television"],
    "Games":    ["gaming"],
}


async def search_reddit_theories(query: str, category: str = "", limit: int = 5) -> list[dict]:
    """
    Returns a list of {title, snippet, subreddit, permalink, score}
    for posts matching `query`, biased toward category-relevant subs.
    """
    subs = CATEGORY_SUBREDDITS.get(category, [])
    results = []

    async with httpx.AsyncClient(timeout=15, headers=HEADERS) as client:
        search_targets = subs if subs else [None]

        for sub in search_targets:
            try:
                if sub:
                    url = f"https://www.reddit.com/r/{sub}/search.json"
                    params = {"q": query, "restrict_sr": "1", "sort": "top",
                              "t": "week", "limit": limit}
                else:
                    url = "https://www.reddit.com/search.json"
                    params = {"q": query, "sort": "top", "t": "week", "limit": limit}

                resp = await client.get(url, params=params)
                if resp.status_code != 200:
                    print(f"⚠️ Reddit search error ({resp.status_code}) for '{query}' in r/{sub}")
                    continue

                data = resp.json()
                for child in data.get("data", {}).get("children", []):
                    post = child.get("data", {})
                    title = post.get("title", "")
                    selftext = (post.get("selftext") or "")[:280]
                    if not title:
                        continue
                    results.append({
                        "title":      title,
                        "snippet":    selftext,
                        "subreddit":  post.get("subreddit", sub or ""),
                        "permalink":  f"https://reddit.com{post.get('permalink', '')}",
                        "score":      post.get("score", 0),
                    })

            except Exception as e:
                print(f"⚠️ Reddit search failed for '{query}' in r/{sub}: {e}")
                continue

    # Highest-scored discussion first, cap total results
    results.sort(key=lambda r: r.get("score", 0), reverse=True)
    return results[:limit]
