import feedparser
import time

async def fetch_ann_news():

    url = "https://www.animenewsnetwork.com/all/rss.xml"
    feed = feedparser.parse(url)

    articles = []
    current_time = time.time()
    last_48_hours = 48 * 60 * 60

    for entry in feed.entries:

        published_ts = time.mktime(entry.published_parsed)

        if current_time - published_ts <= last_48_hours:

            articles.append({
                "title": entry.title,
                "url": entry.link,
                "source": "animenewsnetwork",
                "created_utc": published_ts
            })

    return articles