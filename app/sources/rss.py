import feedparser
import asyncio
from datetime import datetime, timezone
import time
from email.utils import parsedate_to_datetime

RSS_SOURCES = [
    # Hollywood Trade Press
    {"name": "Deadline",       "url": "https://deadline.com/feed/"},
    {"name": "Variety",        "url": "https://variety.com/feed/"},
    {"name": "The Hollywood Reporter", "url": "https://www.hollywoodreporter.com/c/movies/movie-news/feed/"},
    {"name": "SlashFilm",      "url": "https://www.slashfilm.com/feed/"},
    
    # Indian Entertainment
    {"name": "Bollywood Hungama", "url": "https://www.bollywoodhungama.com/feed/"},
    {"name": "Pinkvilla",      "url": "https://www.pinkvilla.com/feed"},
    {"name": "Filmfare",       "url": "https://www.filmfare.com/feeds/feeds.xml"},
    {"name": "Koimoi",         "url": "https://www.koimoi.com/feed/"},
    
    # Anime
    {"name": "Crunchyroll",    "url": "https://feeds.feedburner.com/crunchyroll/rss/anime"},
    {"name": "MyAnimeList",    "url": "https://myanimelist.net/rss/news.xml"},
    
    # Dev / Tech
    {"name": "TechCrunch",     "url": "https://techcrunch.com/feed/"},
    {"name": "The Verge",      "url": "https://www.theverge.com/rss/index.xml"},

    # India news (routed to the india_news account by source name)
    {"name": "The Hindu",       "url": "https://www.thehindu.com/news/national/feeder/default.rss"},
    {"name": "Indian Express",  "url": "https://indianexpress.com/section/india/feed/"},
    {"name": "NDTV",            "url": "https://feeds.feedburner.com/ndtvnews-top-stories"},
    {"name": "Hindustan Times", "url": "https://www.hindustantimes.com/feeds/rss/india-news/rssfeed.xml"},
    {"name": "ESPNcricinfo",    "url": "https://www.espncricinfo.com/rss/content/story/feeds/0.xml"},
]

async def fetch_single_rss_source(source: dict) -> list[dict]:
    """Fetches a single RSS source and parses it into standard article format."""
    def _parse():
        return feedparser.parse(source["url"])
    
    # Run in a thread because feedparser makes synchronous HTTP requests
    feed = await asyncio.to_thread(_parse)
    
    if feed.bozo and hasattr(feed, 'bozo_exception'):
        # Just logging bozo issues, sometimes it still parses entries fine
        pass
        
    articles = []
    
    for entry in feed.entries[:20]:
        title = entry.get("title", "").strip()
        link = entry.get("link", "").strip()
        
        # Get description (summary) or fallback to empty string
        description = entry.get("summary", "")
        # Remove HTML tags if present using simple string ops (since LLM cleans it anyway)
        import re
        description = re.sub(r'<[^>]+>', '', description).strip()
        
        # Parse published date
        published_at = datetime.now(timezone.utc)
        if hasattr(entry, "published"):
            try:
                published_at = parsedate_to_datetime(entry.published)
            except Exception:
                pass
                
        if title and link:
            articles.append({
                "title": title,
                "url": link,
                "description": description,
                "source": source["name"],
                "published_at": published_at
            })
            
    return articles

async def fetch_all_rss_sources() -> list[dict]:
    """
    Fetches all configured RSS sources concurrently, returns combined list.
    Each source failure is caught and logged individually.
    """
    results = await asyncio.gather(
        *(fetch_single_rss_source(s) for s in RSS_SOURCES),
        return_exceptions=True,
    )
    
    articles = []
    for source, result in zip(RSS_SOURCES, results):
        if isinstance(result, Exception):
            print(f"⚠️ RSS fetch failed for {source['name']}: {result}")
            continue
        articles.extend(result)
        
    print(f"📡 Fetched {len(articles)} articles from generic RSS sources.")
    return articles