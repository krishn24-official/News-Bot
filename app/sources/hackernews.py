import httpx
import time
from datetime import datetime, timezone
from app.services.date_utils import normalize_datetime

async def fetch_hackernews_news():
    articles = []
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            top_stories_resp = await client.get("https://hacker-news.firebaseio.com/v0/topstories.json")
            if top_stories_resp.status_code != 200:
                print(f"⚠️ HackerNews API error: {top_stories_resp.status_code}")
                return articles
            
            top_ids = top_stories_resp.json()[:15]
            
            for item_id in top_ids:
                item_resp = await client.get(f"https://hacker-news.firebaseio.com/v0/item/{item_id}.json")
                if item_resp.status_code != 200:
                    continue
                
                item = item_resp.json()
                if not item or item.get("type") != "story":
                    continue
                
                title = item.get("title", "")
                url = item.get("url") or f"https://news.ycombinator.com/item?id={item_id}"
                
                # HackerNews time is Unix epoch in seconds
                published_time = item.get("time")
                published_at = None
                if published_time:
                    published_at = normalize_datetime(datetime.fromtimestamp(published_time, timezone.utc))
                
                if published_at:
                    articles.append({
                        "title": title,
                        "url": url,
                        "source": "hackernews",
                        "description": "",
                        "published_at": published_at
                    })
    except Exception as e:
        print(f"⚠️ HackerNews fetch error: {e}")

    print("📰 HackerNews:", len(articles))
    return articles
