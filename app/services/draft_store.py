"""
Draft store
───────────
Every post the pipeline writes is saved here, and the web dashboard reads it.

MongoDB is the main store, because Render's free disk is wiped on every
restart. When MongoDB is unreachable, drafts fall back to data/drafts.json so
nothing is lost while the app keeps running.

A draft: {id, account, tweets, header, title, source_url, status,
          created_at, post_url}
status: pending → posting → posted, or skipped.
"""

import json
import os
import threading
import uuid
from datetime import datetime, timedelta, timezone

from pymongo import ReturnDocument

from app.db import db

drafts_collection = db.drafts
DRAFT_TTL = timedelta(days=7)

_FILE_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "data", "drafts.json")
_file_lock = threading.Lock()
_mongo_ok = True


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _public(doc: dict) -> dict:
    out = {k: v for k, v in doc.items() if k != "_id"}
    created = out.get("created_at")
    if isinstance(created, datetime):
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        out["created_at"] = created.isoformat()
    return out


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
    global _mongo_ok
    if _mongo_ok:
        print("❌ Drafts: MongoDB unavailable, using data/drafts.json:", repr(error))
    _mongo_ok = False


# ── Public API ───────────────────────────────────────────────────────────────

async def create_draft(account: str, tweets: list[str], source_url: str = "", header: str = "",
                       title: str = "", status: str = "pending", post_url: str = "") -> str:
    draft = {
        "id": uuid.uuid4().hex[:12],
        "account": account,
        "tweets": tweets,
        "header": header,
        "title": title,
        "source_url": source_url,
        "status": status,
        "post_url": post_url,
        "created_at": _now(),
    }
    if _mongo_ok:
        try:
            await drafts_collection.insert_one(dict(draft))
            return draft["id"]
        except Exception as e:
            _mongo_failed(e)
    with _file_lock:
        drafts = _file_load()
        drafts[draft["id"]] = {**draft, "created_at": draft["created_at"].isoformat()}
        _file_save(drafts)
    return draft["id"]


async def list_drafts(account: str = "", status: str = "pending", limit: int = 100) -> list[dict]:
    query: dict = {}
    if account:
        query["account"] = account
    if status:
        query["status"] = status
    if _mongo_ok:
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
    if _mongo_ok:
        try:
            doc = await drafts_collection.find_one({"id": draft_id})
            return _public(doc) if doc else None
        except Exception as e:
            _mongo_failed(e)
    return _file_load().get(draft_id)


async def update_draft(draft_id: str, **fields) -> dict | None:
    if _mongo_ok:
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
        drafts[draft_id].update(fields)
        _file_save(drafts)
        return drafts[draft_id]


async def claim_draft(draft_id: str) -> dict | None:
    """pending → posting, atomically. None if it is gone or someone else took it."""
    if _mongo_ok:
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
