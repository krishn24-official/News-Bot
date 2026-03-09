import feedparser
import time

PRESS_FEEDS = [
    "https://about.netflix.com/en/newsroom/rss",
    "https://www.crunchyroll.com/news/rss"
]

async def fetch_studio_press():

    articles = []

    for feed in PRESS_FEEDS:

        rss = feedparser.parse(feed)

        for entry in rss.entries[:5]:

            articles.append({
                "title": entry.title,
                "url": entry.link,
                "source": "studio_press",
                "created_utc": time.time()
            })

    print("🏢 Studio press:", len(articles))

    return articles