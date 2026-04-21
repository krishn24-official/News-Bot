import feedparser
import time

from app.services.date_utils import normalize_datetime, parse_published_entry

PRESS_FEEDS = [
    "https://about.netflix.com/en/newsroom/rss",
    "https://www.crunchyroll.com/news/rss"
]

async def fetch_studio_press():

    articles = []

    for feed in PRESS_FEEDS:

        rss = feedparser.parse(feed)

        for entry in rss.entries[:5]:
            published_at = parse_published_entry(entry)
            if not published_at:
                published_at = normalize_datetime(time.time())

            articles.append({
                "title": entry.title,
                "url": entry.link,
                "source": "studio_press",
                "published_at": published_at
            })

    print("🏢 Studio press:", len(articles))

    return articles