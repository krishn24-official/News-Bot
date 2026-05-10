import feedparser
import time

from app.services.date_utils import normalize_datetime, parse_published_entry

# Using ScreenRant instead of IMDb (which has no working RSS)
SCREENRANT_RSS = "https://www.screenrant.com/feed/"

async def fetch_imdb_news():
    # IMDb RSS broken, using ScreenRant entertainment news instead
    articles = []

    try:
        feed = feedparser.parse(SCREENRANT_RSS)

        for entry in feed.entries[:15]:
            published_at = parse_published_entry(entry)
            if not published_at:
                published_at = normalize_datetime(time.time())

            articles.append({
                "title": entry.title,
                "url": entry.link,
                "source": "screenrant",
                "published_at": published_at
            })

    except Exception as e:
        print("ScreenRant error:", e)

    print("🎬 IMDb/ScreenRant news:", len(articles))

    return articles