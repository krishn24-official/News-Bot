import httpx
from datetime import datetime, timezone
from app.services.date_utils import normalize_datetime
import dateutil.parser

async def fetch_devto_news():
    articles = []
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get("https://dev.to/api/articles?top=1")
            if resp.status_code != 200:
                print(f"⚠️ Dev.to API error: {resp.status_code}")
                return articles
            
            items = resp.json()[:15]
            
            for item in items:
                title = item.get("title", "")
                url = item.get("url", "")
                description = item.get("description", "")
                
                published_time = item.get("published_at")
                published_at = None
                if published_time:
                    try:
                        published_at = normalize_datetime(dateutil.parser.isoparse(published_time))
                    except Exception:
                        pass
                
                if published_at:
                    articles.append({
                        "title": title,
                        "url": url,
                        "source": "devto",
                        "description": description,
                        "published_at": published_at
                    })
    except Exception as e:
        print(f"⚠️ Dev.to fetch error: {e}")

    print("📰 Dev.to:", len(articles))
    return articles
