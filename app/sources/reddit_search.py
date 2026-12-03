"""
Reddit Theory Search
────────────────────
Read-only search through Reddit's official API (see reddit_api.py for the
free setup). Used by the trend deep-dive to pull fan theories and
discussion around a trending entity/topic.

Keep this to on-demand calls (triggered only when something is actually
trending), not part of the main polling loop.
"""

from app.sources.reddit_api import reddit_get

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
    Empty when Reddit is not configured or does not answer.
    """
    subs = CATEGORY_SUBREDDITS.get(category, [])
    results = []

    for sub in subs or [None]:
        if sub:
            path = f"/r/{sub}/search"
            params = {"q": query, "restrict_sr": "1", "sort": "top", "t": "week", "limit": limit}
        else:
            path = "/search"
            params = {"q": query, "sort": "top", "t": "week", "limit": limit}

        data = await reddit_get(path, params)
        if not data:
            continue

        for child in data.get("data", {}).get("children", []):
            post = child.get("data", {})
            title = post.get("title", "")
            if not title:
                continue
            results.append({
                "title":      title,
                "snippet":    (post.get("selftext") or "")[:280],
                "subreddit":  post.get("subreddit", sub or ""),
                "permalink":  f"https://reddit.com{post.get('permalink', '')}",
                "score":      post.get("score", 0),
            })

    # Highest-scored discussion first, cap total results
    results.sort(key=lambda r: r.get("score", 0), reverse=True)
    return results[:limit]
