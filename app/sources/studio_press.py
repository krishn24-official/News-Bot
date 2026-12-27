import feedparser
import time

from app.services.date_utils import normalize_datetime, parse_published_entry

# Using entertainment news sources instead of studio press (broken)
PRESS_FEEDS = [
    "https://collider.com/feed/",
    "https://www.screenrant.com/feed/"
]

async def fetch_studio_press():

    articles = []

    for feed in PRESS_FEEDS:

        try:
            rss = feedparser.parse(feed)
        except Exception as e:
            print("Studio press RSS error:", e)
            continue

        for entry in rss.entries[:5]:
            published_at = parse_published_entry(entry)
            if not published_at:
                published_at = normalize_datetime(time.time())

            articles.append({
                "title": entry.title,
                "url": entry.link,
                "source": "entertainment_news",
                "published_at": published_at
            })

    print("🏢 Studio press:", len(articles))

    return articles