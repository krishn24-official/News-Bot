import feedparser
import time

from app.services.date_utils import parse_published_entry

CRUNCHYROLL_RSS = "https://www.crunchyroll.com/newsrss"


async def fetch_crunchyroll_news():

    articles = []

    try:

        feed = feedparser.parse(CRUNCHYROLL_RSS)

        for entry in feed.entries:
            published_at = parse_published_entry(entry)
            if not published_at:
                continue

            articles.append({
                "title": entry.title,
                "url": entry.link,
                "source": "crunchyroll",
                "published_at": published_at
            })

    except Exception as e:
        print("Crunchyroll RSS error:", e)

    print("🍥 Crunchyroll:", len(articles))

    return articles