import os
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import DuplicateKeyError

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI")

if not MONGO_URI:
    raise ValueError("❌ MONGO_URI is not set in .env file")

client = AsyncIOMotorClient(
    MONGO_URI,
    serverSelectionTimeoutMS=5000
)

db = client.newsdb
collection = db.articles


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

        # keep first document
        ids.pop(0)

        await collection.delete_many({"_id": {"$in": ids}})

    print("🧹 Duplicate URLs cleaned")


# 🔥 Create indexes safely
async def create_indexes():
    try:

        indexes = await collection.index_information()

        # Clean duplicates once before creating unique index
        if "url_1" not in indexes:
            await clean_duplicate_urls()

        # Reddit index
        if "reddit_id_1" not in indexes:
            await collection.create_index(
                "reddit_id",
                unique=True,
                partialFilterExpression={"reddit_id": {"$exists": True}}
            )

        # YouTube index
        if "youtube_id_1" not in indexes:
            await collection.create_index(
                "youtube_id",
                unique=True,
                partialFilterExpression={"youtube_id": {"$exists": True}}
            )

        # URL index
        if "url_1" not in indexes:
            await collection.create_index("url", unique=True)

        print("✅ DB indexes ready")

    except Exception as e:
        print("❌ Index creation error:", e)


# 🔥 Save news (skip duplicates)
async def save_news(article):
    try:

        # Normalize URL
        if "youtube.com/watch" in article["url"]:
            article["url"] = article["url"].split("&")[0]
        else:
            article["url"] = article["url"].split("?")[0]

        existing = await collection.find_one({"url": article["url"]})

        if existing:
            print("⚠️ Duplicate skipped:", article["title"])
            return False

        await collection.insert_one(article)

        print("✅ Saved:", article["title"])
        return True

    except DuplicateKeyError:
        print("⚠️ Duplicate skipped (index):", article["title"])
        return False

    except Exception as e:
        print("❌ DB Error:", e)
        return False


# 🔥 Get all stored news
async def get_all_news():

    news_list = []

    async for article in collection.find().sort("_id", -1):
        article["_id"] = str(article["_id"])
        news_list.append(article)

    return news_list