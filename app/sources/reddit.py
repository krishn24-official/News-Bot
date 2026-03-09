# import httpx
# import time

# async def get_reddit_news(hours=48):
#     url = "https://www.reddit.com/r/movies/new.json"
#     headers = {"User-Agent": "ai-news-agent"}

#     posts = []

#     try:
#         async with httpx.AsyncClient(timeout=10) as client:
#             response = await client.get(url, headers=headers)

#             if response.status_code != 200:
#                 print("❌ Reddit API Error:", response.status_code)
#                 return []

#             data = response.json()

#         current_time = time.time()
#         time_limit = hours * 60 * 60  # convert hours to seconds

#         for post in data["data"]["children"]:
#             post_data = post["data"]
#             post_time = post_data["created_utc"]

#             # Keep only posts within time limit
#             if current_time - post_time <= time_limit:
#                 posts.append({
#                     "reddit_id": post_data["id"],   # 🔥 UNIQUE ID (important)
#                     "title": post_data["title"],
#                     "url": post_data["url"],
#                     "source": "reddit",
#                     "created_utc": post_time
#                 })

#         print(f"✅ Reddit Fresh Posts: {len(posts)}")

#     except Exception as e:
#         print("❌ Reddit Fetch Error:", e)

#     return posts