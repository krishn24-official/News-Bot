"""
Draft store
───────────
Every post the pipeline writes is saved here, and the web dashboard reads it.

MongoDB is the main store, because Render's free disk is wiped on every
restart. When MongoDB is unreachable, drafts fall back to data/drafts.json so
nothing is lost while the app keeps running.

A draft: {id, account, tweets, header, title, source_url, image_url, score,
          trend, status, created_at, posted_at, post_url}
trend: the Google Trends search term the story matched when written, or "".
status: pending → posting → posted, or skipped.
"""

import json
import os
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

from pymongo import ReturnDocument

from app.db import db

drafts_collection = db.drafts
DRAFT_TTL = timedelta(days=7)

_FILE_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "data", "drafts.json")
_file_lock = threading.Lock()
# After a MongoDB error, drafts use the file for a while, then MongoDB is
# tried again and the file's drafts are moved back into it.
MONGO_RETRY_SECONDS = 300
_mongo_retry_at = 0.0   # time.monotonic() when MongoDB may be tried again; 0 = up


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _public(doc: dict) -> dict:
    out = {k: v for k, v in doc.items() if k != "_id"}
    for key in ("created_at", "posted_at"):
        value = out.get(key)
        if isinstance(value, datetime):
            out[key] = _aware(value).isoformat()
    return out


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _parse_time(value) -> datetime | None:
    if isinstance(value, datetime):
        return _aware(value)
    if isinstance(value, str) and value:
        try:
            return _aware(datetime.fromisoformat(value))
        except ValueError:
            return None
    return None


# ── File fallback ────────────────────────────────────────────────────────────

def _file_load() -> dict:
    if not os.path.exists(_FILE_PATH):
        return {}
    try:
        with open(_FILE_PATH, encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return {}


def _file_save(drafts: dict) -> None:
    cutoff = _now() - DRAFT_TTL
    drafts = {
        key: value for key, value in drafts.items()
        if datetime.fromisoformat(value["created_at"]) >= cutoff
    }
    os.makedirs(os.path.dirname(_FILE_PATH), exist_ok=True)
    tmp = _FILE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(drafts, handle, ensure_ascii=False)
    os.replace(tmp, _FILE_PATH)


def _mongo_failed(error: Exception) -> None:
    global _mongo_retry_at
    if not _mongo_retry_at:
        print(f"❌ Drafts: MongoDB unavailable, using data/drafts.json and retrying in "
              f"{MONGO_RETRY_SECONDS // 60} min:", repr(error))
    _mongo_retry_at = time.monotonic() + MONGO_RETRY_SECONDS


async def _move_file_drafts_to_mongo() -> None:
    """Copies the drafts written to the file while MongoDB was down into MongoDB, then drops them from the file."""
    with _file_lock:
        pending = _file_load()
    for draft_id, draft in pending.items():
        doc = dict(draft)
        for key in ("created_at", "posted_at"):
            doc[key] = _parse_time(doc.get(key))   # MongoDB's TTL index and queries need real dates
        await drafts_collection.replace_one({"id": draft_id}, doc, upsert=True)
    if pending:
        with _file_lock:
            left = {k: v for k, v in _file_load().items() if k not in pending}
            _file_save(left)
        print(f"✅ Drafts: moved {len(pending)} drafts from data/drafts.json back to MongoDB")


async def _mongo_ready() -> bool:
    """True when MongoDB should be used. Retries it once the wait after a failure is over."""
    global _mongo_retry_at
    if not _mongo_retry_at:
        return True
    if time.monotonic() < _mongo_retry_at:
        return False
    try:
        await _move_file_drafts_to_mongo()
    except Exception as e:
        _mongo_retry_at = 0.0          # so _mongo_failed logs the new failure once
        _mongo_failed(e)
        return False
    _mongo_retry_at = 0.0
    print("✅ Drafts: MongoDB reachable again")
    return True


# ── Public API ───────────────────────────────────────────────────────────────

async def create_draft(account: str, tweets: list[str], source_url: str = "", header: str = "",
                       title: str = "", status: str = "pending", post_url: str = "",
                       image_url: str = "", score: int = 50, trend: str = "") -> str:
    now = _now()
    draft = {
        "id": uuid.uuid4().hex[:12],
        "account": account,
        "tweets": tweets,
        "header": header,
        "title": title,
        "source_url": source_url,
        "image_url": image_url,
        "score": score,
        "trend": trend,
        "status": status,
        "post_url": post_url,
        "created_at": now,
        "posted_at": now if status == "posted" else None,
    }
    if await _mongo_ready():
        try:
            await drafts_collection.insert_one(dict(draft))
            return draft["id"]
        except Exception as e:
            _mongo_failed(e)
    with _file_lock:
        drafts = _file_load()
        drafts[draft["id"]] = {**draft, "created_at": now.isoformat(),
                               "posted_at": now.isoformat() if status == "posted" else None}
        _file_save(drafts)
    return draft["id"]


async def list_drafts(account: str = "", status: str = "pending", limit: int = 100) -> list[dict]:
    query: dict = {}
    if account:
        query["account"] = account
    if status:
        query["status"] = status
    if await _mongo_ready():
        try:
            cursor = drafts_collection.find(query).sort("created_at", -1).limit(limit)
            return [_public(doc) async for doc in cursor]
        except Exception as e:
            _mongo_failed(e)
    drafts = [
        d for d in _file_load().values()
        if all(d.get(k) == v for k, v in query.items())
    ]
    drafts.sort(key=lambda d: d["created_at"], reverse=True)
    return drafts[:limit]


async def get_draft(draft_id: str) -> dict | None:
    if await _mongo_ready():
        try:
            doc = await drafts_collection.find_one({"id": draft_id})
            return _public(doc) if doc else None
        except Exception as e:
            _mongo_failed(e)
    return _file_load().get(draft_id)


async def recent_drafts(account: str, since: datetime, limit: int = 300) -> list[dict]:
    """Drafts of any status for one account, created or posted after `since`."""
    if await _mongo_ready():
        try:
            cursor = drafts_collection.find({
                "account": account,
                "$or": [{"created_at": {"$gte": since}}, {"posted_at": {"$gte": since}}],
            }).sort("created_at", -1).limit(limit)
            return [_public(doc) async for doc in cursor]
        except Exception as e:
            _mongo_failed(e)
    out = []
    for d in _file_load().values():
        if d.get("account") != account:
            continue
        created, posted = _parse_time(d.get("created_at")), _parse_time(d.get("posted_at"))
        if (created and created >= since) or (posted and posted >= since):
            out.append(d)
    out.sort(key=lambda d: d["created_at"], reverse=True)
    return out[:limit]


def posted_time(draft: dict) -> datetime | None:
    """When a posted draft went out. Older drafts have no posted_at."""
    if draft.get("status") != "posted":
        return None
    return _parse_time(draft.get("posted_at"))


def created_time(draft: dict) -> datetime | None:
    return _parse_time(draft.get("created_at"))


async def update_draft(draft_id: str, **fields) -> dict | None:
    if fields.get("status") == "posted" and "posted_at" not in fields:
        fields["posted_at"] = _now()
    if await _mongo_ready():
        try:
            doc = await drafts_collection.find_one_and_update(
                {"id": draft_id}, {"$set": fields}, return_document=ReturnDocument.AFTER
            )
            return _public(doc) if doc else None
        except Exception as e:
            _mongo_failed(e)
    with _file_lock:
        drafts = _file_load()
        if draft_id not in drafts:
            return None
        drafts[draft_id].update({
            k: v.isoformat() if isinstance(v, datetime) else v for k, v in fields.items()
        })
        _file_save(drafts)
        return drafts[draft_id]


async def move_draft(draft_id: str, status: str, allowed_from: set[str]) -> dict | None:
    """
    Changes the status only if it is one of allowed_from, in one step. A draft
    that went out through the X API (it has a post_url) never goes back to
    pending. None if it is gone or in another state.
    """
    fields = {"status": status, "posted_at": _now() if status == "posted" else None}
    if await _mongo_ready():
        try:
            query: dict = {"id": draft_id, "status": {"$in": sorted(allowed_from)}}
            if status == "pending":
                query["post_url"] = {"$in": ["", None]}
            doc = await drafts_collection.find_one_and_update(
                query, {"$set": fields}, return_document=ReturnDocument.AFTER)
            return _public(doc) if doc else None
        except Exception as e:
            _mongo_failed(e)
    with _file_lock:
        drafts = _file_load()
        draft = drafts.get(draft_id)
        if not draft or draft.get("status") not in allowed_from or (status == "pending" and draft.get("post_url")):
            return None
        draft.update({k: v.isoformat() if isinstance(v, datetime) else v for k, v in fields.items()})
        _file_save(drafts)
        return draft


async def claim_draft(draft_id: str) -> dict | None:
    """pending → posting, atomically. None if it is gone or someone else took it."""
    if await _mongo_ready():
        try:
            doc = await drafts_collection.find_one_and_update(
                {"id": draft_id, "status": "pending"}, {"$set": {"status": "posting"}},
                return_document=ReturnDocument.AFTER,
            )
            return _public(doc) if doc else None
        except Exception as e:
            _mongo_failed(e)
    with _file_lock:
        drafts = _file_load()
        draft = drafts.get(draft_id)
        if not draft or draft.get("status") != "pending":
            return None
        draft["status"] = "posting"
        _file_save(drafts)
        return draft


async def publish_draft(draft_id: str) -> dict:
    """
    Posts a pending draft through the X API (only for accounts with X tokens).
    Returns {"ok", "url", "error"}. A failed post goes back to pending.
    """
    from app.services import x_poster

    draft = await claim_draft(draft_id)
    if draft is None:
        return {"ok": False, "url": "", "error": "This draft was already handled or has expired."}

    result = await x_poster.post_to_x(draft["account"], draft["tweets"])
    if result["ok"]:
        await update_draft(draft_id, status="posted", post_url=result["url"])
    else:
        await update_draft(draft_id, status="pending")
    return result


async def create_draft_indexes() -> None:
    try:
        info = await drafts_collection.index_information()
        if "id_1" not in info:
            await drafts_collection.create_index("id", unique=True)
        if "account_1_status_1_created_at_-1" not in info:
            await drafts_collection.create_index([("account", 1), ("status", 1), ("created_at", -1)])
        if "created_at_1" not in info:
            # MongoDB deletes drafts a week after they were written
            await drafts_collection.create_index("created_at", expireAfterSeconds=int(DRAFT_TTL.total_seconds()))
        print("✅ Draft indexes ready")
    except Exception as e:
        print("❌ Draft index error:", e)
