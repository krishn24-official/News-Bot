import feedparser
import time

MAL_RSS = "https://myanimelist.net/rss/news.xml"


async def fetch_mal_news():

    articles = []

    try:

        feed = feedparser.parse(MAL_RSS)

        for entry in feed.entries:

            published_ts = time.mktime(entry.published_parsed)

            articles.append({
                "title": entry.title,
                "url": entry.link,
                "source": "myanimelist",
                "created_utc": published_ts
            })

    except Exception as e:
        print("MAL RSS error:", e)

    print("📊 MAL News:", len(articles))

    return articles