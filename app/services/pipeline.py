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
from app.sources.hackernews          import fetch_hackernews_news
from app.sources.github_trending     import fetch_github_trending
from app.sources.devto               import fetch_devto_news
from app.sources.reddit_programming  import fetch_reddit_programming_news
from app.sources.rss                 import fetch_all_rss_sources

from app.services.keyword_filter     import filter_news
from app.services.ai_service         import generate_tweet, categorize_news, generate_deepdive_thread, classify_and_extract, generate_listicle_thread
from app.services.article_fetcher    import fetch_full_article, fetch_html
from app.services.listicle_detector  import is_listicle
from app.services.listicle_extractor import extract_list_items
from app.services.hashtag_service    import generate_hashtags
from app.services.notifier           import send_telegram, send_telegram_thread, ACCOUNT_CHAT_IDS
from app.services.account_router     import classify_account
from app.db                          import (
    save_news, record_entity_mention, mark_deepdive_posted,
    remember_url_locally, url_seen_locally,
)
from app.services.date_utils         import normalize_datetime
from app.services.entity_extraction  import extract_entities
from app.services.trend_service      import is_trending, can_deepdive
from app.sources.reddit_search       import search_reddit_theories
from app.sources.wiki_fetch          import fetch_wiki_context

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


async def handle_trend_deepdive(entity_key: str, display_name: str, article: dict, category: str, account: str):
    """
    Fired in the background when an entity crosses the trending threshold.
    Gathers Reddit theories + wiki/lore context, generates a thread, and
    posts it to Telegram tagged as a deep-dive (separate from the plain
    news tweet, which is posted regardless).
    """
    try:
        print(f"🔥 Trending: '{display_name}' — starting deep-dive enrichment")

        reddit_task = search_reddit_theories(display_name, category=category, limit=5)
        wiki_task = fetch_wiki_context(display_name)
        full_content_task = fetch_full_article(article.get("url", ""))
        reddit_results, wiki_context, full_content = await asyncio.gather(reddit_task, wiki_task, full_content_task)

        reddit_snippets = [
            f"{r['title']} — {r['snippet']}" if r.get("snippet") else r["title"]
            for r in reddit_results
        ]

        thread = await generate_deepdive_thread(
            topic=display_name,
            article_title=article.get("title", ""),
            article_url=article.get("url", ""),
            reddit_snippets=reddit_snippets,
            wiki_context=wiki_context,
            full_content=full_content,
        )

        chat_id = ACCOUNT_CHAT_IDS.get(account)
        await send_telegram_thread(thread, header=f"🔥 TRENDING: {display_name}", chat_id=chat_id)
        await mark_deepdive_posted(entity_key)

        print(f"✅ Deep-dive posted for '{display_name}' ({len(thread)} tweets) to {account}")

    except Exception as e:
        print(f"❌ Deep-dive error for '{display_name}':", repr(e))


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
    hn_news              = await fetch_hackernews_news()
    gh_trending          = await fetch_github_trending()
    devto_news           = await fetch_devto_news()
    reddit_prog          = await fetch_reddit_programming_news()
    rss_articles         = await fetch_all_rss_sources()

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
        + hn_news
        + gh_trending
        + devto_news
        + reddit_prog
        + rss_articles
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

        classification = await classify_and_extract(title, description)
        category = classification["category"]
        entities = classification["entities"]
        
        article["category"] = category
        print(f"🏷️ Category: {category}")

        account = classify_account(category, title, description, article.get("source", ""))
        print(f"📬 Routed to: {account} ({category})")

        saved = await save_news(article)
        if saved is None and url_seen_locally(url):
            print("⏭ Already sent while the database was down, skipping")
            continue
        if saved is False:
            print("⏭ Already seen, skipping")
            continue

        if account == "unrouted":
            if saved is None:
                remember_url_locally(url)
            print(f"⏭ Unrouted category '{category}', skipping Telegram post")
            continue

        # TODO: Consider fetching full_content concurrently for the batch using asyncio.gather if latency becomes high
        start_time = asyncio.get_running_loop().time()
        
        raw_html = await fetch_html(url)
        full_content = await fetch_full_article(url, html_content=raw_html)
        
        elapsed = asyncio.get_running_loop().time() - start_time
        print(f"📄 Full article fetched ({len(full_content)} chars) in {elapsed:.1f}s")

        hashtags = generate_hashtags(title, category)

        if is_listicle(title):
            list_items = await extract_list_items(url, raw_html=raw_html)
            thread = await generate_listicle_thread(title, url, list_items, full_content)
            chat_id = ACCOUNT_CHAT_IDS.get(account)
            sent = await send_telegram_thread(thread, header="📋 " + title, chat_id=chat_id)
            if not sent:
                print(f"⚠️ Telegram did not accept the listicle for {account}")
                continue
            if saved is None:
                remember_url_locally(url)
            sent_count += 1
            print(f"✅ Sent to Telegram ({sent_count}/20) to {account} as Listicle Thread")
        else:
            tweet_text = await generate_tweet(title, url, hashtags, description, full_content=full_content, category=category)
            await asyncio.sleep(2)
            print("📝 Tweet Preview:\n", tweet_text)
            chat_id = ACCOUNT_CHAT_IDS.get(account)
            sent = await send_telegram(tweet_text, chat_id=chat_id)
            if not sent:
                print(f"⚠️ Telegram did not accept the post for {account}")
                continue
            if saved is None:
                remember_url_locally(url)
            sent_count += 1
            print(f"✅ Sent to Telegram ({sent_count}/20) to {account}")

        # ── Trend tracking + deep-dive trigger (Lane B) ─────────────────────
        # Runs alongside the plain news tweet above (Lane A) — doesn't block it.
        try:
            for entity in entities:
                await record_entity_mention(
                    entity_key=entity["key"],
                    display_name=entity["display"],
                    category=category,
                    source=article.get("source", ""),
                    url=url,
                )

                if await is_trending(entity["key"]) and await can_deepdive(entity["key"]):
                    asyncio.create_task(
                        handle_trend_deepdive(entity["key"], entity["display"], article, category, account)
                    )
        except Exception as e:
            print("❌ Trend tracking error:", repr(e))

        await asyncio.sleep(2)

    print(f"\n✅ Pipeline Completed — {sent_count} tweets sent")