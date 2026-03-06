import httpx
import time

async def fetch_trending_anime():

    url = "https://www.reddit.com/r/anime/hot.json"

    headers = {"User-Agent": "anime-news-bot"}

    articles = []

    async with httpx.AsyncClient() as client:

        try:

            response = await client.get(url, headers=headers)

            data = response.json()

            for post in data["data"]["children"][:10]:

                post_data = post["data"]

                articles.append({
                    "title": post_data["title"],
                    "url": f"https://reddit.com{post_data['permalink']}",
                    "source": "anime_trending",
                    "created_utc": post_data["created_utc"]
                })

        except Exception as e:
            print("Trending anime error:", e)

    print("🔥 Trending Anime:", len(articles))

    return articles