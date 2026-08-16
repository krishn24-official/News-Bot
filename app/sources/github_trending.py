import httpx
from bs4 import BeautifulSoup
import time
from datetime import datetime, timezone
from app.services.date_utils import normalize_datetime

async def fetch_github_trending():
    articles = []
    url = "https://github.com/trending?since=daily"
    headers = {"User-Agent": "Mozilla/5.0"}
    
    try:
        async with httpx.AsyncClient(timeout=15, headers=headers) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                print(f"⚠️ GitHub Trending fetch error: {resp.status_code}")
                return articles
            
            soup = BeautifulSoup(resp.text, 'html.parser')
            articles_html = soup.find_all('article', class_='Box-row')
            
            # Since GitHub trending doesn't provide an exact publish time, we assume now.
            published_at = normalize_datetime(datetime.now(timezone.utc))
            
            for row in articles_html[:15]:
                h2 = row.find('h2', class_='h3 lh-condensed')
                if not h2:
                    continue
                a_tag = h2.find('a')
                if not a_tag:
                    continue
                
                repo_url = "https://github.com" + a_tag.get('href', '')
                repo_name = a_tag.text.strip().replace('\n', '').replace(' ', '')
                
                p_desc = row.find('p', class_='col-9 color-fg-muted my-1 pr-4')
                description = p_desc.text.strip() if p_desc else ""
                
                title = f"Trending Repo: {repo_name}"
                
                articles.append({
                    "title": title,
                    "url": repo_url,
                    "source": "github_trending",
                    "description": description,
                    "published_at": published_at
                })
    except Exception as e:
        print(f"⚠️ GitHub Trending fetch error: {e}")

    print("📰 GitHub Trending:", len(articles))
    return articles
