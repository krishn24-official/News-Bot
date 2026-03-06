import feedparser

async def fetch_rss_news():
    feed = feedparser.parse("https://rss.cnn.com/rss/edition.rss")

    articles = []

    for entry in feed.entries[:5]:
        articles.append({
            "title": entry.title,
            "link": entry.link
        })

    return articles