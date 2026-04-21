# import feedparser
# import time

# TWITTER_FEEDS = [
#     "https://nitter.net/Crunchyroll/rss",
#     "https://nitter.net/netflixanime/rss",
#     "https://nitter.net/MarvelStudios/rss"
# ]

# async def fetch_twitter_news():

#     articles = []

#     for feed in TWITTER_FEEDS:

#         rss = feedparser.parse(feed)

#         for entry in rss.entries[:5]:

#             articles.append({
#                 "title": entry.title,
#                 "url": entry.link,
#                 "source": "twitter",
#                 "created_utc": time.time()
#             })

#     print("🐦 Twitter news:", len(articles))

#     return articles