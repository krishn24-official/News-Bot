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
from app.sources.imdb_news           import fetch_imdb_news
from app.sources.studio_press        import fetch_studio_press
from app.sources.hackernews          import fetch_hackernews_news
from app.sources.github_trending     import fetch_github_trending
from app.sources.devto               import fetch_devto_news
from app.sources.reddit_programming  import fetch_reddit_programming_news
from app.sources.rss                 import fetch_all_rss_sources

from app.services.keyword_filter     import filter_news
from app.services.ai_service         import (
    generate_tweet, generate_deepdive_thread, classify_and_extract, generate_listicle_thread,
    groq_exhausted, groq_failures,
)
from app.services.article_fetcher    import fetch_full_article, fetch_html, extract_image, extract_summary
from app.services                    import post_plan, trend_feed
from app.services.text_utils         import is_same_story
from app.services.listicle_detector  import is_listicle
from app.services.listicle_extractor import extract_list_items
from app.services.hashtag_service    import generate_hashtags
from app.services.notifier           import ACCOUNT_CHAT_IDS
from app.services                    import x_poster
from app.services                    import draft_store
from app.services.telegram_actions   import send_draft, send_posted_notice, TELEGRAM_ENABLED
from app.services.account_router     import classify_account
from app.db                          import (
    save_news, news_seen, record_entity_mention, mark_deepdive_posted,
    remember_url_locally, normalize_article_url,
)
from app.services.date_utils         import normalize_datetime
from app.services.trend_service      import is_trending, can_deepdive
from app.sources.reddit_search       import search_reddit_theories
from app.sources.wiki_fetch          import fetch_wiki_context

from datetime import datetime, timedelta, timezone
import asyncio
import os

MAX_POSTS_PER_CYCLE = 20
# Keeps a busy feed (India news) from filling every slot in a cycle
MAX_PER_ACCOUNT_PER_CYCLE = int(os.getenv("MAX_PER_ACCOUNT_PER_CYCLE", "4"))
# Groq calls that fail in a row (bad key, outage, retired model) before the
# cycle stops. Articles it could not handle are not marked seen.
MAX_GROQ_FAILURES_IN_A_ROW = 3
# Added to a draft's score when its story matches a current Google trend
TREND_SCORE_BOOST = 25

# Deep-dive tasks run in the background. asyncio keeps only a weak reference
# to a task, so they are held here until they finish.
_background_tasks: set[asyncio.Task] = set()


async def mark_seen(article: dict) -> None:
    """Records the article so later cycles skip it (in MongoDB, or locally while it is down)."""
    if await save_news(article) is None:
        remember_url_locally(article.get("url", ""))


async def deliver(account: str, tweets: list[str], source_url: str = "", header: str = "",
                  title: str = "", image_url: str = "", score: int = 50, trend: str = "") -> bool:
    """
    Saves the draft for the web dashboard, and also sends it to Telegram when
    TELEGRAM_ENABLED is on. Auto mode posts straight to X (within the daily
    cap and spacing) and saves it as already posted.
    """
    x_ready = x_poster.prepare_for_x(tweets)
    if not x_ready:
        return False
    chat_id = ACCOUNT_CHAT_IDS.get(account)

    allowed, reason = await x_poster.can_autopost(account)
    if allowed:
        result = await x_poster.post_to_x(account, x_ready)
        if result["ok"]:
            await draft_store.create_draft(account, x_ready, source_url, header, title,
                                           status="posted", post_url=result["url"],
                                           image_url=image_url, score=score, trend=trend)
            if TELEGRAM_ENABLED and chat_id:
                await send_posted_notice(chat_id, x_ready, result["url"], header)
            return True
        print(f"⚠️ Auto-post failed for {account}, saving as a draft: {result['error']}")
    elif x_poster.account_mode(account) == "auto":
        print(f"⏸ Not auto-posting to {account}: {reason}. Saving as a draft.")

    draft_id = await draft_store.create_draft(account, x_ready, source_url, header, title,
                                              image_url=image_url, score=score, trend=trend)
    if TELEGRAM_ENABLED:
        await send_draft(account, chat_id, x_ready, source_url=source_url, header=header, draft_id=draft_id)
    return True


# Status for the dashboard. Resets when the server restarts.
pipeline_state = {"running": False, "last_started": None, "last_finished": None, "last_sent": 0}
_pipeline_lock = asyncio.Lock()


async def run_pipeline():
    """Runs one cycle, unless one is already running (scheduler, startup, or the dashboard)."""
    if _pipeline_lock.locked():
        print("⏭ Pipeline already running, skipping this trigger")
        return
    async with _pipeline_lock:
        pipeline_state["running"] = True
        pipeline_state["last_started"] = datetime.now(timezone.utc).isoformat()
        try:
            pipeline_state["last_sent"] = await _run_pipeline_cycle()
        finally:
            pipeline_state["running"] = False
            pipeline_state["last_finished"] = datetime.now(timezone.utc).isoformat()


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
            account=account,
        )
        if not thread:
            return

        await deliver(account, thread, source_url=article.get("url", ""),
                      header=f"🔥 TRENDING: {display_name}", title=article.get("title", ""),
                      image_url=article.get("image_url", ""), score=70)
        await mark_deepdive_posted(entity_key)

        print(f"✅ Deep-dive posted for '{display_name}' ({len(thread)} tweets) to {account}")

    except Exception as e:
        print(f"❌ Deep-dive error for '{display_name}':", repr(e))


# Sources fetched at the same time. The free server has little memory and CPU.
SOURCES_AT_ONCE = 4
SOURCE_TIMEOUT_SECONDS = 120


async def _fetch_all_sources() -> list[dict]:
    """Every source's articles. One source that fails or hangs does not cost the others their cycle."""
    sources = [
        fetch_youtube_news, fetch_animecorner_news, fetch_ann_news,
        # fetch_screenrant_news,
        fetch_crunchyroll_news, fetch_mal_news, fetch_boxoffice_news,
        # fetch_trending_anime,
        fetch_imdb_news, fetch_studio_press, fetch_hackernews_news, fetch_github_trending,
        fetch_devto_news, fetch_reddit_programming_news, fetch_all_rss_sources,
    ]
    slots = asyncio.Semaphore(SOURCES_AT_ONCE)

    async def fetch(source) -> list[dict]:
        async with slots:
            return await asyncio.wait_for(source(), SOURCE_TIMEOUT_SECONDS)

    results = await asyncio.gather(*(fetch(source) for source in sources), return_exceptions=True)
    articles: list[dict] = []
    for source, result in zip(sources, results):
        if isinstance(result, Exception):
            print(f"⚠️ {getattr(source, '__name__', 'A source')} failed: {result!r}")
        else:
            articles.extend(result or [])
    return articles


async def _run_pipeline_cycle() -> int:

    print("🚀 Running News Pipeline...")

    # ── Fetch from all sources ───────────────────────────────────────────────
    all_articles = await _fetch_all_sources()

    print("📰 Total Articles:", len(all_articles))
    print(f"🔎 Will filter and send up to {MAX_POSTS_PER_CYCLE} posts this cycle")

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

    # Deduplicate by URL after sorting latest-first. Compared the way the
    # database stores them, so two links to one article are not both written up
    # (an article is marked seen only after its draft is saved).
    seen_urls = set()
    deduped = []
    for article in filtered_articles:
        url = normalize_article_url(article.get("url", ""))
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        deduped.append(article)

    # Take the newest article from each source in turn. Busy feeds (tech, India
    # news) otherwise fill every slot and anime never gets a turn.
    by_source: dict[str, list] = {}
    for article in deduped:
        by_source.setdefault(article.get("source", ""), []).append(article)
    interleaved = []
    while any(by_source.values()):
        for queue in by_source.values():
            if queue:
                interleaved.append(queue.pop(0))

    # Stories people are searching for right now go first, so the per-cycle
    # and per-day caps never crowd them out. Matching costs no AI calls.
    trends = await trend_feed.current_trends()
    for article in interleaved:
        article["trend"] = trend_feed.match_trend(article.get("title", ""), trends)
    interleaved.sort(key=lambda a: not a["trend"])   # stable: keeps the source rotation
    print(f"📈 Articles matching a current trend: {sum(1 for a in interleaved if a['trend'])}")

    filtered_articles = interleaved[:50]

    sent_count = 0
    sent_per_account: dict[str, int] = {}
    # This account's drafts from the last two days, loaded once per cycle:
    # used to skip a story already written up and to cap drafts per day.
    recent_by_account: dict[str, list[dict]] = {}
    day_start = post_plan.now_ist().replace(hour=0, minute=0, second=0, microsecond=0)
    groq_failures_in_a_row = 0

    for article in filtered_articles:

        if sent_count >= MAX_POSTS_PER_CYCLE:
            break

        title       = article.get("title", "")
        url         = article.get("url", "")
        description = article.get("description", "")

        if title.startswith("New video detected"):
            print(f"⏭ Skipping generic title: {title}")
            continue

        # Cheap checks first: every AI call counts against Groq's daily tokens.
        if await news_seen(url):
            continue
        if groq_exhausted():
            print("⛔ Groq's daily limit is used up on every model. Stopping; unseen articles wait for the next cycle.")
            break

        print("\n==============================")
        print("Processing:", title)
        print("URL:", url)

        classification = await classify_and_extract(title, description)
        if groq_exhausted():
            # The classifier failed for lack of budget, not because the story is off-topic.
            print("⛔ Groq's daily limit ran out mid-cycle. Stopping.")
            break
        if classification["failed"]:
            # No answer from Groq (outage, bad key, retired model). The category
            # is unknown, so the article is left unseen for a later cycle.
            groq_failures_in_a_row += 1
            if groq_failures_in_a_row >= MAX_GROQ_FAILURES_IN_A_ROW:
                print(f"⛔ Groq failed {groq_failures_in_a_row} times in a row. Stopping; articles wait for the next cycle.")
                break
            print("⚠️ Groq gave no answer, leaving this article for a later cycle")
            continue
        groq_failures_in_a_row = 0
        category = classification["category"]
        entities = classification["entities"]
        
        article["category"] = category
        print(f"🏷️ Category: {category}")

        account = classify_account(category, title, description, article.get("source", ""))
        print(f"📬 Routed to: {account} ({category})")

        # An article is marked seen only once it is drafted or deliberately
        # skipped. These two skips are not marked, so it can go out in a later cycle.
        if account != "unrouted" and sent_per_account.get(account, 0) >= MAX_PER_ACCOUNT_PER_CYCLE:
            print(f"⏭ {account} already has {MAX_PER_ACCOUNT_PER_CYCLE} posts this cycle")
            continue
        if TELEGRAM_ENABLED and account != "unrouted" and not ACCOUNT_CHAT_IDS.get(account):
            print(f"⏭ No Telegram chat set for '{account}', keeping it for later")
            continue

        if account == "unrouted":
            await mark_seen(article)
            print(f"⏭ Unrouted category '{category}', skipping")
            continue

        if account not in recent_by_account:
            recent_by_account[account] = await draft_store.recent_drafts(
                account, datetime.now(timezone.utc) - timedelta(hours=48))
        recent = recent_by_account[account]

        # The same story from another site, or a rewrite of it, is a duplicate
        # post on X. Marked seen, so it does not come back.
        twin = next((d for d in recent if d.get("title") and is_same_story(title, d["title"])), None)
        if twin:
            await mark_seen(article)
            print(f"⏭ Same story as an earlier draft: {twin['title'][:70]}")
            continue
        made_today = sum(1 for d in recent
                         if (draft_store.created_time(d) or day_start) >= day_start)
        # A story people are searching for right now may go past the daily
        # limit, up to its own allowance, so a trend late in the day still
        # gets written up. Not marked seen: it can go out tomorrow.
        daily_limit = post_plan.DRAFTS_PER_DAY
        if article.get("trend"):
            daily_limit += post_plan.TRENDING_EXTRA_PER_DAY
        if made_today >= daily_limit:
            print(f"⏭ {account} already has {made_today} drafts today (limit {daily_limit})")
            continue
        if made_today >= post_plan.DRAFTS_PER_DAY:
            print(f"📈 Past the daily limit for {account}, but '{article['trend']}' is trending")

        start_time = asyncio.get_running_loop().time()

        raw_html = await fetch_html(url)
        full_content = await fetch_full_article(url, html_content=raw_html)
        summary = extract_summary(raw_html)
        image_url = article.get("image_url") or extract_image(raw_html, url)
        article["image_url"] = image_url

        elapsed = asyncio.get_running_loop().time() - start_time
        print(f"📄 Full article fetched ({len(full_content)} chars, image: {'yes' if image_url else 'no'}) in {elapsed:.1f}s")

        # With only a headline, the model can only repeat it. Skip those.
        details = max(description, summary, key=len)
        if len(full_content) < 200 and len(details) < 120:
            await mark_seen(article)
            print("⏭ Not enough detail beyond the headline, skipping")
            continue

        hashtags = generate_hashtags(title, category) if x_poster.hashtags_enabled(account) else ""
        trend = article.get("trend", "")
        score = 50 + (20 if image_url else 0) + (20 if len(full_content) >= 1200 else 10 if full_content else 0)
        if trend:
            # Readers are already searching for it, and X pushes a post by its
            # engagement in the first hours.
            score += TREND_SCORE_BOOST
            print(f"📈 Trending now: '{trend}'")
        failures_before = groq_failures()

        if is_listicle(title):
            list_items = await extract_list_items(url, raw_html=raw_html)
            thread = await generate_listicle_thread(title, url, list_items, full_content, account=account)
            sent = bool(thread) and await deliver(account, thread, source_url=url, header="📋 " + title,
                                                  title=title, image_url=image_url, score=score, trend=trend)
            kind = "listicle thread"
        else:
            tweet_text = await generate_tweet(
                title, url, hashtags, details, full_content=full_content,
                category=category, account=account, include_link=x_poster.INCLUDE_LINKS,
                trend=trend,
            )
            print("📝 Tweet Preview:\n", tweet_text)
            sent = bool(tweet_text) and await deliver(account, [tweet_text], source_url=url, title=title,
                                                      image_url=image_url, score=score, trend=trend)
            kind = "post"

        if not sent and groq_failures() > failures_before:
            # Groq failed while writing it: try this article again next cycle.
            print(f"⚠️ Groq failed while writing the {kind} for {account}, leaving it for a later cycle")
            if groq_exhausted():
                print("⛔ Groq's daily limit ran out mid-cycle. Stopping.")
                break
            continue
        await mark_seen(article)
        if not sent:
            # The model's answer was unusable (repeated the headline, etc.): do not retry.
            print(f"⚠️ Could not deliver the {kind} for {account}")
            continue
        recent.insert(0, {"title": title, "created_at": datetime.now(timezone.utc).isoformat()})
        sent_count += 1
        sent_per_account[account] = sent_per_account.get(account, 0) + 1
        print(f"✅ Delivered {kind} ({sent_count}/{MAX_POSTS_PER_CYCLE}) to {account}")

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
                    task = asyncio.create_task(
                        handle_trend_deepdive(entity["key"], entity["display"], article, category, account)
                    )
                    _background_tasks.add(task)
                    task.add_done_callback(_background_tasks.discard)
        except Exception as e:
            print("❌ Trend tracking error:", repr(e))

        await asyncio.sleep(2)

    print(f"\n✅ Pipeline Completed — {sent_count} tweets sent")
    return sent_count
