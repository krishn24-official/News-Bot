import feedparser
import time
import re

from app.services.date_utils import parse_published_entry


def clean_description(text: str) -> str:
    """Strip HTML tags and limit to 500 chars."""
    text = re.sub(r"<[^>]+>", "", text).strip()
    return text[:500] if text else ""


async def fetch_animecorner_news():

    url = "https://animecorner.me/feed/"
    feed = feedparser.parse(url)

    articles = []
    current_time = time.time()
    last_48_hours = 48 * 60 * 60

    for entry in feed.entries:

        published_at = parse_published_entry(entry)
        if not published_at:
            continue

        if (time.time() - published_at.timestamp()) <= last_48_hours:
            description = ""
            if hasattr(entry, "summary"):
                description = clean_description(entry.summary)
            elif hasattr(entry, "content") and entry.content:
                description = clean_description(entry.content[0].get("value", ""))

            articles.append({
                "title": entry.title,
                "url": entry.link,
                "source": "animecorner",
                "description": description,
                "published_at": published_at
            })

    print("📰 AnimeCorner:", len(articles))
    return articles