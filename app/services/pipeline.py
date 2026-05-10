"""
News Pipeline
─────────────
Fetches articles → filters → generates AI tweet → sends to Telegram.
"""

from app.sources.youtube_rss         import fetch_youtube_news
from app.sources.animecorner         import fetch_animecorner_news
from app.sources.animenewsnetwork    import fetch_ann_news
# from app.sources.screenrant          import fetch_screenrant_news
from app.sources.crunchyroll         import fetch_crunchyroll_news
from app.sources.mal_news            import fetch_mal_news
from app.sources.boxoffice           import fetch_boxoffice_news
# from app.sources.anime_trending      import fetch_trending_anime
from app.sources.google_trends       import fetch_google_trends
from app.sources.imdb_news           import fetch_imdb_news
from app.sources.studio_press        import fetch_studio_press

from app.services.keyword_filter     import filter_news
from app.services.ai_service         import generate_tweet, categorize_news
from app.services.hashtag_service    import generate_hashtags
from app.services.notifier           import send_telegram
from app.db                          import save_news
from app.services.date_utils         import normalize_datetime

from datetime import datetime, timedelta, timezone
import asyncio


# ✅ FIXED: moved outside function
def filter_recent_articles(articles):
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=24)

    fresh = []

    for article in articles:
        published = article.get("published_at") or article.get("created_utc")
        title = article.get("title", "<untitled>")

        published = normalize_datetime(published)
        if not published:
            print("DEBUG DATE:", title, "-> invalid or missing published_at")
            continue

        print("DEBUG DATE:", title, published)
        article["published_at"] = published

        if published >= cutoff:
            fresh.append(article)

    print(f"🕒 Articles within 24h: {len(fresh)}")
    return fresh


async def run_pipeline():

    print("🚀 Running News Pipeline...")

    # ── Fetch from all sources ───────────────────────────────────────────────
    youtube_articles     = await fetch_youtube_news()
    animecorner_articles = await fetch_animecorner_news()
    ann_articles         = await fetch_ann_news()
    # screenrant_articles  = await fetch_screenrant_news()
    crunchyroll_articles = await fetch_crunchyroll_news()
    mal_articles         = await fetch_mal_news()
    boxoffice_articles   = await fetch_boxoffice_news()
    # trending_articles    = await fetch_trending_anime()
    google_trends        = await fetch_google_trends()
    imdb_news            = await fetch_imdb_news()
    studio_news          = await fetch_studio_press()

    all_articles = (
        youtube_articles
        + animecorner_articles
        + ann_articles
        # + screenrant_articles
        + crunchyroll_articles
        + mal_articles
        + boxoffice_articles
        # + trending_articles
        + google_trends
        + imdb_news
        + studio_news
    )

    print("📰 Total Articles:", len(all_articles))
    print("🔎 Will filter and send up to 20 posts this cycle")

    # ✅ APPLY 24h FILTER FIRST
    fresh_articles = filter_recent_articles(all_articles)

    # ✅ THEN keyword filter
    filtered_articles = filter_news(fresh_articles)

    print("🔎 Filtered Articles:", len(filtered_articles))

    # ✅ Sort latest first
    filtered_articles.sort(
        key=lambda x: x.get("published_at", datetime.min),
        reverse=True
    )

    # Deduplicate by URL after sorting latest-first
    seen_urls = set()
    deduped = []
    for article in filtered_articles:
        url = article.get("url", "")
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        deduped.append(article)

    filtered_articles = deduped[:50]

    sent_count = 0

    for article in filtered_articles:

        if sent_count >= 20:
            break

        title       = article.get("title", "")
        url         = article.get("url", "")
        description = article.get("description", "")

        if title.startswith("New video detected"):
            print(f"⏭ Skipping generic title: {title}")
            continue

        print("\n==============================")
        print("Processing:", title)
        print("URL:", url)

        category = await categorize_news(title, description)
        article["category"] = category
        print(f"🏷️ Category: {category}")

        saved = await save_news(article)
        if not saved:
            print("⏭ Already seen, skipping")
            continue

        hashtags = generate_hashtags(title)

        tweet_text = await generate_tweet(title, url, hashtags, description)
        await asyncio.sleep(2)

        print("📝 Tweet Preview:\n", tweet_text)

        await send_telegram(tweet_text)
        sent_count += 1

        print(f"✅ Sent to Telegram ({sent_count}/20)")
        await asyncio.sleep(1)

    print(f"\n✅ Pipeline Completed — {sent_count} tweets sent")