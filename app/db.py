import os
import time
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import DuplicateKeyError
from datetime import datetime, timezone

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI")

if not MONGO_URI:
    raise ValueError("❌ MONGO_URI is not set in .env file")

client = AsyncIOMotorClient(
    MONGO_URI,
    serverSelectionTimeoutMS=30000
)

db = client.newsdb
collection = db.articles
tweets_collection = db.tweets      # ← new collection for Make.com
entity_mentions_collection = db.entity_mentions   # ← trend tracking
trend_status_collection = db.trend_status         # ← deep-dive cooldown


# 🔥 Clean duplicate URLs before creating index
async def clean_duplicate_urls():

    pipeline = [
        {
            "$group": {
                "_id": "$url",
                "ids": {"$push": "$_id"},
                "count": {"$sum": 1}
            }
        },
        {
            "$match": {"count": {"$gt": 1}}
        }
    ]

    duplicates = collection.aggregate(pipeline)

    async for doc in duplicates:
        ids = doc["ids"]
        ids.pop(0)  # keep first document
        await collection.delete_many({"_id": {"$in": ids}})

    print("🧹 Duplicate URLs cleaned")


# 🔥 Create indexes safely
async def create_indexes():
    try:

        indexes = await collection.index_information()

        if "url_1" not in indexes:
            await clean_duplicate_urls()

        if "reddit_id_1" not in indexes:
            await collection.create_index(
                "reddit_id",
                unique=True,
                partialFilterExpression={"reddit_id": {"$exists": True}}
            )

        if "youtube_id_1" not in indexes:
            await collection.create_index(
                "youtube_id",
                unique=True,
                partialFilterExpression={"youtube_id": {"$exists": True}}
            )

        if "url_1" not in indexes:
            await collection.create_index("url", unique=True)

        # Index for Make.com to query pending tweets efficiently
        tweet_indexes = await tweets_collection.index_information()
        if "status_1" not in tweet_indexes:
            await tweets_collection.create_index("status")
        if "created_at_1" not in tweet_indexes:
            await tweets_collection.create_index("created_at")

        # Trend checks run for every entity of every article: without these, each one reads the
        # whole collection, which only grows.
        await entity_mentions_collection.create_index([("entity_key", 1), ("mentioned_at", -1)])
        await trend_status_collection.create_index("entity_key")

        print("✅ DB indexes ready")

    except Exception as e:
        print("❌ Index creation error:", e)


# After a MongoDB error, the database is skipped for a while (each try can
# hang for serverSelectionTimeoutMS) and then tried again.
DB_RETRY_SECONDS = 300
_db_retry_at = 0.0   # time.monotonic() when MongoDB may be tried again; 0 = up
_local_seen = None
_SEEN_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "seen_urls.txt")


def _db_available() -> bool:
    return time.monotonic() >= _db_retry_at


def _db_failed(error: Exception) -> None:
    global _db_retry_at
    if _db_available():
        print(f"❌ DB unavailable, retrying in {DB_RETRY_SECONDS // 60} min. "
              "Articles are remembered locally meanwhile:", error)
    _db_retry_at = time.monotonic() + DB_RETRY_SECONDS


def _db_ok() -> None:
    global _db_retry_at
    if _db_retry_at:
        print("✅ DB reachable again")
    _db_retry_at = 0.0


# Query parameters that name the article itself (item?id=123, watch?v=...).
# Every other parameter is tracking or decoration and is dropped.
_ID_PARAMS = {"id", "v", "p", "story_id", "storyid", "article_id", "articleid", "newsid", "item_id"}


def normalize_article_url(url: str) -> str:
    url = (url or "").strip()
    if "?" not in url:
        return url
    base, _, query = url.partition("?")
    query = query.split("#")[0]
    kept = [pair for pair in query.split("&") if pair.split("=")[0].lower() in _ID_PARAMS]
    return f"{base}?{'&'.join(kept)}" if kept else base


def _load_local_seen() -> set:
    global _local_seen
    if _local_seen is None:
        _local_seen = set()
        if os.path.exists(_SEEN_PATH):
            with open(_SEEN_PATH, encoding="utf-8") as handle:
                _local_seen.update(line.strip() for line in handle if line.strip())
    return _local_seen


def url_seen_locally(url: str) -> bool:
    return normalize_article_url(url) in _load_local_seen()


def remember_url_locally(url: str) -> None:
    url = normalize_article_url(url)
    if not url or url in _load_local_seen():
        return
    os.makedirs(os.path.dirname(_SEEN_PATH), exist_ok=True)
    with open(_SEEN_PATH, "a", encoding="utf-8") as handle:
        handle.write(url + "\n")
    _local_seen.add(url)


async def news_seen(url: str) -> bool:
    """
    True when this article was handled before. Checked before any AI call:
    classifying old articles again every cycle used up Groq's daily tokens.
    """
    url = normalize_article_url(url)
    if not url:
        return True
    if url_seen_locally(url):
        return True
    if not _db_available():
        return False
    try:
        found = await collection.find_one({"url": url}, {"_id": 1}) is not None
    except Exception as e:
        _db_failed(e)
        return False
    _db_ok()
    return found


# 🔥 Save news article (skip duplicates)
# True = saved, False = duplicate, None = database unreachable
async def save_news(article):
    url = normalize_article_url(article.get("url", ""))
    title = article.get("title", "<untitled>")
    if not url:
        print("⚠️ No URL found, skipping article:", title)
        return False

    article["url"] = url

    if not _db_available():
        return None

    try:
        existing = await collection.find_one({"url": url})

        if existing:
            _db_ok()
            print("⚠️ Duplicate skipped:", title)
            return False

        await collection.insert_one(article)
        _db_ok()
        print("✅ Saved:", article["title"])
        return True

    except DuplicateKeyError:
        print("⚠️ Duplicate skipped (index):", article["title"])
        return False

    except Exception as e:
        _db_failed(e)
        return None


# 🔥 Save generated tweet to 'tweets' collection
# Make.com watches this collection for status = "pending"
# and updates to status = "posted" after tweeting
async def save_tweet(tweet_doc: dict) -> bool:
    try:
        await tweets_collection.insert_one(tweet_doc)
        print("🐦 Tweet queued:", tweet_doc.get("title", "")[:60])
        return True

    except Exception as e:
        print("❌ Tweet save error:", e)
        return False


# 🔥 Get all pending tweets (used by Make.com / n8n / manual check)
async def get_pending_tweets():
    tweets = []
    async for tweet in tweets_collection.find({"status": "pending"}).sort("created_at", 1):
        tweet["_id"] = str(tweet["_id"])
        tweets.append(tweet)
    return tweets


# 🔥 Mark a tweet as posted (called by Make.com webhook or manual script)
async def mark_tweet_posted(tweet_id: str):
    from bson import ObjectId
    await tweets_collection.update_one(
        {"_id": ObjectId(tweet_id)},
        {"$set": {"status": "posted"}}
    )


# 🔥 Get all stored news
async def get_all_news(limit: int = 100, skip: int = 0):
    news_list = []
    async for article in collection.find().sort("_id", -1).skip(skip).limit(limit):
        article["_id"] = str(article["_id"])
        news_list.append(article)
    return news_list


# ── Birthday dedup ─────────────────────────────────────────────────────────────

async def was_birthday_posted(name: str, month: int, day: int) -> bool:
    """Returns True if we already posted this person's birthday this year."""
    year = datetime.now().year
    existing = await db.birthdays.find_one({
        "name": name, "month": month, "day": day, "year": year
    })
    return existing is not None


async def mark_birthday_posted(name: str, month: int, day: int):
    """Saves a record so we don't repost the same birthday."""
    from datetime import datetime
    year = datetime.now().year
    await db.birthdays.insert_one({
        "name": name, "month": month, "day": day,
        "year": year, "posted_at": datetime.now()
    })


# ── On This Day dedup ──────────────────────────────────────────────────────────

async def was_event_posted(title: str, event_year: int) -> bool:
    """Returns True if this anniversary event was already posted today."""
    today = datetime.now()
    existing = await db.events_posted.find_one({
        "title":      title,
        "event_year": event_year,
        "posted_day": today.day,
        "posted_month": today.month,
        "posted_year":  today.year,
    })
    return existing is not None


async def mark_event_posted(title: str, event_year: int):
    today = datetime.now()
    await db.events_posted.insert_one({
        "title":        title,
        "event_year":   event_year,
        "posted_day":   today.day,
        "posted_month": today.month,
        "posted_year":  today.year,
        "posted_at":    today,
    })


# ── Trend tracking ─────────────────────────────────────────────────────────────

async def record_entity_mention(entity_key: str, display_name: str, category: str,
                                  source: str, url: str, mentioned_at: datetime = None):
    """Logs one sighting of an entity/topic from one article. Used to compute velocity."""
    await entity_mentions_collection.insert_one({
        "entity_key":   entity_key,
        "display_name": display_name,
        "category":     category,
        "source":       source,
        "url":          url,
        "mentioned_at": mentioned_at or datetime.now(timezone.utc),
    })


async def count_recent_distinct_sources(entity_key: str, since) -> int:
    """How many DISTINCT sources have mentioned this entity since `since`."""
    sources = await entity_mentions_collection.distinct(
        "source",
        {"entity_key": entity_key, "mentioned_at": {"$gte": since}}
    )
    return len(sources)


async def get_last_deepdive(entity_key: str):
    """Returns last deep-dive datetime for this entity, or None."""
    doc = await trend_status_collection.find_one({"entity_key": entity_key})
    return doc.get("last_deepdive_at") if doc else None


async def mark_deepdive_posted(entity_key: str):
    await trend_status_collection.update_one(
        {"entity_key": entity_key},
        {"$set": {"last_deepdive_at": datetime.now(timezone.utc)}},
        upsert=True,
    )


# ── Characters (MongoDB) ───────────────────────────────────────────────────────

async def get_characters_by_birthday(month: int, day: int):
    """Fetch characters from the MongoDB collection born on this day."""
    characters = []
    async for char in db.characters.find({"birth_month": month, "birth_day": day}):
        characters.append({
            "type": "character",
            "name": char.get("name", ""),
            "series": char.get("anime_ids", ["Unknown"])[0].replace("anime_", "").replace("-", " ").title() if char.get("anime_ids") else "",
            "favourites": char.get("popularity", 0),
            "birth_month": month,
            "birth_day": day,
            "image": char.get("image")
        })
    return characters
