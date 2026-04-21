import feedparser
import time

from app.services.date_utils import normalize_datetime, parse_published_entry

async def fetch_imdb_news():

    feed = feedparser.parse("https://www.imdb.com/news/movie?rss=1")

    articles = []

    for entry in feed.entries[:10]:
        published_at = parse_published_entry(entry)
        if not published_at:
            published_at = normalize_datetime(time.time())

        articles.append({
            "title": entry.title,
            "url": entry.link,
            "source": "imdb",
            "published_at": published_at
        })

    print("🎬 IMDb news:", len(articles))

    return articles