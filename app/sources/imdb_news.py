import feedparser
import time

async def fetch_imdb_news():

    feed = feedparser.parse("https://www.imdb.com/news/movie?rss=1")

    articles = []

    for entry in feed.entries[:10]:

        articles.append({
            "title": entry.title,
            "url": entry.link,
            "source": "imdb",
            "created_utc": time.time()
        })

    print("🎬 IMDb news:", len(articles))

    return articles