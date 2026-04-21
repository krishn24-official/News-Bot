import httpx
import time

from app.services.date_utils import normalize_datetime

async def fetch_trending_anime():

    url = "https://www.reddit.com/r/anime/hot.json"

    headers = {"User-Agent": "anime-news-bot"}

    articles = []

    async with httpx.AsyncClient() as client:

        try:
            response = await client.get(url, headers=headers)
            data = response.json()
            children = data.get("data", {}).get("children", [])[:10]

            for post in children:
                post_data = post.get("data", {})
                title = post_data.get("title", "")
                permalink = post_data.get("permalink", "")
                created = normalize_datetime(post_data.get("created_utc") or time.time())

                if not title or not permalink or not created:
                    continue

                articles.append({
                    "title": title,
                    "url": f"https://reddit.com{permalink}",
                    "source": "anime_trending",
                    "description": post_data.get("selftext", ""),
                    "published_at": created
                })

        except Exception as e:
            print("Trending anime error:", e)

    print("🔥 Trending Anime:", len(articles))

    return articles