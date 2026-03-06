import feedparser
import time

BOXOFFICE_RSS = "https://www.boxofficemojo.com/rss/"

async def fetch_boxoffice_news():

    articles = []

    try:

        feed = feedparser.parse(BOXOFFICE_RSS)

        for entry in feed.entries:

            published_ts = time.mktime(entry.published_parsed)

            articles.append({
                "title": entry.title,
                "url": entry.link,
                "source": "boxoffice",
                "created_utc": published_ts
            })

    except Exception as e:
        print("BoxOffice error:", e)

    print("💰 Box Office:", len(articles))

    return articles