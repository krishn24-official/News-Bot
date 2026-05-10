import asyncio
import sys
sys.path.append('.')

from app.sources.youtube_rss import fetch_youtube_news
from app.sources.animecorner import fetch_animecorner_news
from app.sources.animenewsnetwork import fetch_ann_news
from app.sources.crunchyroll import fetch_crunchyroll_news
from app.sources.mal_news import fetch_mal_news
from app.sources.boxoffice import fetch_boxoffice_news
from app.sources.google_trends import fetch_google_trends
from app.sources.imdb_news import fetch_imdb_news
from app.sources.studio_press import fetch_studio_press

async def test_sources():
    print("Testing news sources...")

    try:
        youtube = await fetch_youtube_news()
        print(f"YouTube: {len(youtube)} articles")
    except Exception as e:
        print(f"YouTube error: {e}")

    try:
        animecorner = await fetch_animecorner_news()
        print(f"AnimeCorner: {len(animecorner)} articles")
    except Exception as e:
        print(f"AnimeCorner error: {e}")

    try:
        ann = await fetch_ann_news()
        print(f"ANN: {len(ann)} articles")
    except Exception as e:
        print(f"ANN error: {e}")

    try:
        crunchyroll = await fetch_crunchyroll_news()
        print(f"Crunchyroll: {len(crunchyroll)} articles")
    except Exception as e:
        print(f"Crunchyroll error: {e}")

    try:
        mal = await fetch_mal_news()
        print(f"MAL: {len(mal)} articles")
    except Exception as e:
        print(f"MAL error: {e}")

    try:
        boxoffice = await fetch_boxoffice_news()
        print(f"BoxOffice: {len(boxoffice)} articles")
    except Exception as e:
        print(f"BoxOffice error: {e}")

    try:
        google = await fetch_google_trends()
        print(f"Google Trends: {len(google)} articles")
    except Exception as e:
        print(f"Google Trends error: {e}")

    try:
        imdb = await fetch_imdb_news()
        print(f"IMDb: {len(imdb)} articles")
    except Exception as e:
        print(f"IMDb error: {e}")

    try:
        studio = await fetch_studio_press()
        print(f"Studio Press: {len(studio)} articles")
    except Exception as e:
        print(f"Studio Press error: {e}")

if __name__ == "__main__":
    asyncio.run(test_sources())