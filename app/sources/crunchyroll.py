import feedparser
import time

CRUNCHYROLL_RSS = "https://www.crunchyroll.com/newsrss"


async def fetch_crunchyroll_news():

    articles = []

    try:

        feed = feedparser.parse(CRUNCHYROLL_RSS)

        for entry in feed.entries:

            published_ts = time.mktime(entry.published_parsed)

            articles.append({
                "title": entry.title,
                "url": entry.link,
                "source": "crunchyroll",
                "created_utc": published_ts
            })

    except Exception as e:
        print("Crunchyroll RSS error:", e)

    print("🍥 Crunchyroll:", len(articles))

    return articles