from datetime import datetime, timezone

from app.services.date_utils import normalize_datetime
from app.sources.reddit_api import reddit_get, reddit_configured

PROGRAMMING_SUBS = ["programming", "webdev"]


async def fetch_reddit_programming_news():
    articles = []
    if not reddit_configured():
        return articles

    for sub in PROGRAMMING_SUBS:
        data = await reddit_get(f"/r/{sub}/hot", {"limit": 10})
        if not data:
            continue

        for child in data.get("data", {}).get("children", []):
            post = child.get("data", {})
            title = post.get("title", "")

            if not title or post.get("stickied"):
                continue

            # For external links, use the external URL. Otherwise use the permalink.
            url = post.get("url")
            permalink = f"https://reddit.com{post.get('permalink', '')}"
            if not url or "reddit.com" in url:
                url = permalink

            selftext = (post.get("selftext") or "")[:500]

            published_time = post.get("created_utc")
            published_at = None
            if published_time:
                published_at = normalize_datetime(datetime.fromtimestamp(published_time, timezone.utc))

            if published_at:
                articles.append({
                    "title": title,
                    "url": url,
                    "source": f"reddit_r_{sub}",
                    "description": selftext,
                    "published_at": published_at
                })

    print("📰 Reddit Programming:", len(articles))
    return articles
