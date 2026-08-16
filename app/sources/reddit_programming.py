import httpx
from datetime import datetime, timezone
from app.services.date_utils import normalize_datetime

HEADERS = {"User-Agent": "ai-news-agent-bot/1.0"}

PROGRAMMING_SUBS = ["programming", "webdev"]

async def fetch_reddit_programming_news():
    articles = []
    
    async with httpx.AsyncClient(timeout=15, headers=HEADERS) as client:
        for sub in PROGRAMMING_SUBS:
            url = f"https://www.reddit.com/r/{sub}/hot.json"
            params = {"limit": 10}
            try:
                resp = await client.get(url, params=params)
                if resp.status_code != 200:
                    print(f"⚠️ Reddit Programming API error for r/{sub}: {resp.status_code}")
                    continue
                
                data = resp.json()
                for child in data.get("data", {}).get("children", []):
                    post = child.get("data", {})
                    title = post.get("title", "")
                    
                    if not title or post.get("stickied"):
                        continue
                    
                    # For external links, use the external URL. Otherwise use the permalink.
                    url = post.get("url")
                    permalink = f"https://reddit.com{post.get('permalink', '')}"
                    if not url or "reddit.com" in url:
                        url = permalink
                        
                    selftext = (post.get("selftext") or "")[:500]
                    
                    published_time = post.get("created_utc")
                    published_at = None
                    if published_time:
                        published_at = normalize_datetime(datetime.fromtimestamp(published_time, timezone.utc))
                    
                    if published_at:
                        articles.append({
                            "title": title,
                            "url": url,
                            "source": f"reddit_r_{sub}",
                            "description": selftext,
                            "published_at": published_at
                        })
            except Exception as e:
                print(f"⚠️ Reddit Programming fetch error for r/{sub}: {e}")

    print("📰 Reddit Programming:", len(articles))
    return articles
