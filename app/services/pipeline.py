# from app.sources.reddit import get_reddit_news
from app.sources.youtube_rss import fetch_youtube_news
from app.sources.youtube_rss import fetch_fast_youtube
from app.sources.animecorner import fetch_animecorner_news
from app.sources.animenewsnetwork import fetch_ann_news
from app.sources.screenrant import fetch_screenrant_news

from app.services.keyword_filter import filter_news
from app.services.ai_service import summarize_news
from app.db import save_news
from app.services.notifier import send_telegram
from app.services.hashtag_service import generate_hashtags
from app.sources.crunchyroll import fetch_crunchyroll_news
from app.sources.mal_news import fetch_mal_news
from app.sources.boxoffice import fetch_boxoffice_news
from app.sources.anime_trending import fetch_trending_anime
from app.sources.youtube_trailer_monitor import fetch_fast_youtube
from app.sources.google_trends import fetch_google_trends
from app.sources.twitter_rss import fetch_twitter_news
from app.sources.imdb_news import fetch_imdb_news
from app.sources.studio_press import fetch_studio_press

import asyncio


async def run_pipeline():

    print("🚀 Running News Pipeline...")

    # fetch sources
    # reddit_articles = await get_reddit_news()
    youtube_articles = await fetch_youtube_news()
    youtube_fast_articles = await fetch_fast_youtube()
    animecorner_articles = await fetch_animecorner_news()
    ann_articles = await fetch_ann_news()
    screenrant_articles = await fetch_screenrant_news()
    crunchyroll_articles = await fetch_crunchyroll_news()
    mal_articles = await fetch_mal_news()
    boxoffice_articles = await fetch_boxoffice_news()
    trending_articles = await fetch_trending_anime()
    # youtube_fast_articles = await fetch_fast_youtube()
    google_trends = await fetch_google_trends()
    twitter_news = await fetch_twitter_news()
    imdb_news = await fetch_imdb_news()
    studio_news = await fetch_studio_press()

    # combine sources
    all_articles = (
    # reddit_articles
    youtube_articles
    + youtube_fast_articles
    + animecorner_articles
    + ann_articles
    + screenrant_articles
    + crunchyroll_articles
    + mal_articles
    + boxoffice_articles
    + trending_articles
    + google_trends
    + twitter_news
    + imdb_news
    + studio_news
)

    print("📰 Total Articles:", len(all_articles))

    # filter unwanted posts
    filtered_articles = filter_news(all_articles)

    print("🔎 Filtered Articles:", len(filtered_articles))

    # limit AI usage
    filtered_articles = filtered_articles[:50]

    sent_count = 0

    for article in filtered_articles:

        # stop after sending 5 new articles
        if sent_count >= 20:
            break

        print("Processing:", article["title"])

        title = article["title"].lower()

        # skip AI for trailers
        if "trailer" in title or "teaser" in title:
            summary = article["title"]
        else:
            summary = await summarize_news(article["title"])
            await asyncio.sleep(2)

        article["summary"] = summary

        saved = await save_news(article)

        if saved:

            hashtags = generate_hashtags(article["title"])

            message = f"""
<b>📰 {article['title']}</b>

{summary}

📡 Source: {article.get("source","news")}

🔗 <a href="{article['url']}">Watch / Read</a>

{hashtags}
"""

            await send_telegram(message)

            sent_count += 1

    print("✅ Pipeline Completed")