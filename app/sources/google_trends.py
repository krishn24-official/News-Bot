from pytrends.request import TrendReq
import time

from app.services.date_utils import normalize_datetime

KEYWORDS = ["anime", "naruto", "one piece", "jujutsu kaisen"]

async def fetch_google_trends():

    articles = []

    try:

        pytrends = TrendReq()

        pytrends.build_payload(KEYWORDS, timeframe="now 1-d")

        data = pytrends.related_queries()

        for keyword in data:
            rising = data[keyword].get("rising")
            if rising is not None:
                for topic in rising.head(3)["query"]:
                    articles.append({
                        "title": f"Trending anime topic: {topic}",
                        "url": "https://trends.google.com",
                        "source": "google_trends",
                        "description": f"Trending topic for {keyword} in Google Trends.",
                        "published_at": normalize_datetime(time.time())
                    })

    except Exception as e:

        print("⚠ Google Trends blocked (429). Skipping this cycle.")

    print("🔥 Google Trends:", len(articles))

    return articles