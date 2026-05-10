import asyncio
from app.sources.animecorner import fetch_animecorner_news
from datetime import datetime, timezone, timedelta

async def test():
    articles = await fetch_animecorner_news()
    print(f'Total AnimeCorner articles: {len(articles)}')
    
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=24)
    
    recent = 0
    for article in articles:
        pub_time = article.get('published_at')
        if pub_time and pub_time >= cutoff:
            recent += 1
    
    print(f'Articles in last 24h: {recent}')
    if articles:
        print(f'Newest: {articles[0]["published_at"]} - {articles[0]["title"][:50]}')
        print(f'Oldest: {articles[-1]["published_at"]} - {articles[-1]["title"][:50]}')

asyncio.run(test())
