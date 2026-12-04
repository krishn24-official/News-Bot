from dotenv import load_dotenv
load_dotenv()

import asyncio
import hmac
import ipaddress
import os
import socket
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlparse

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware

from app.scheduler                   import start_scheduler
from app.services.pipeline           import run_pipeline, pipeline_state
from app.services                    import draft_store, x_poster, post_plan
from app.db                          import get_all_news, create_indexes

app = FastAPI()

# The dashboard on Vercel calls this API from the browser. Extra origins can be
# listed in FRONTEND_ORIGINS (comma separated).
_extra_origins = [o.strip() for o in (os.getenv("FRONTEND_ORIGINS") or "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173",
                   "http://localhost:8000", "http://127.0.0.1:8000"] + _extra_origins,
    allow_origin_regex=r"https://[a-z0-9-]+\.vercel\.app",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

DASHBOARD_PASSWORD = (os.getenv("DASHBOARD_PASSWORD") or "").strip()

ACCOUNT_LABELS = {
    "anime": "Anime",
    "hollywood": "Hollywood",
    "indian": "Bollywood",
    "dev": "Tech",
    "india_news": "India news",
}


def require_key(x_dashboard_key: str = Header(default="")) -> None:
    """Every /api route needs the dashboard password in the X-Dashboard-Key header."""
    if not DASHBOARD_PASSWORD:
        raise HTTPException(503, "Set DASHBOARD_PASSWORD on the server first.")
    if not hmac.compare_digest(x_dashboard_key.encode(), DASHBOARD_PASSWORD.encode()):
        raise HTTPException(401, "Wrong password.")


@app.api_route("/", methods=["GET", "HEAD"])
async def root():
    return {"status": "AI News Agent Running 🚀"}


@app.api_route("/ping", methods=["GET", "HEAD"])
async def ping():
    """Public, no password: the dashboard and uptime pingers use it to wake the server."""
    return {"status": "alive", "pipeline_running": pipeline_state["running"]}


async def _run_pipeline_safely():
    try:
        await run_pipeline()
    except Exception as e:
        print(f"Pipeline error: {repr(e)}")


@app.on_event("startup")
async def startup_event():
    try:
        print("🔥 Startup Event Triggered")

        # 1️⃣ Create DB indexes
        await create_indexes()
        await draft_store.create_draft_indexes()

        async def delayed_startup_tasks():
            # Yield control to the event loop so Uvicorn can finish booting and bind to the port
            await asyncio.sleep(3)
            await _run_pipeline_safely()

        # 2️⃣ Run a cycle right away. On Render's free plan this is also what
        # catches up after the server wakes from sleep.
        app.state.startup_run = asyncio.create_task(delayed_startup_tasks())

        # 3️⃣ Start scheduler for future runs
        start_scheduler(run_pipeline)

        # 4️⃣ Optional: Telegram copies of drafts (TELEGRAM_ENABLED=true)
        from app.services.telegram_actions import poll_telegram_buttons
        app.state.telegram_listener = asyncio.create_task(poll_telegram_buttons())

        if not DASHBOARD_PASSWORD:
            print("⚠️ DASHBOARD_PASSWORD is not set: the dashboard API will refuse every request")

    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"Error during startup: {repr(e)}")


# ── Dashboard API (password protected) ────────────────────────────────────────

async def _account_plan(account: str) -> dict:
    since = datetime.now(timezone.utc) - timedelta(hours=30)
    recent = await draft_store.recent_drafts(account, since)
    posted = [t for t in (draft_store.posted_time(d) for d in recent) if t]
    return post_plan.plan(account, posted)


@app.get("/api/status", dependencies=[Depends(require_key)])
async def api_status():
    plans = await asyncio.gather(*(_account_plan(key) for key in ACCOUNT_LABELS))
    accounts = [
        {
            "key": key,
            "label": label,
            "handle": x_poster.account_handle(key) if x_poster.has_credentials(key) else "",
            "mode": x_poster.account_mode(key),
            "posts_today": plan["posts_today"],
            "plan": plan,
        }
        for (key, label), plan in zip(ACCOUNT_LABELS.items(), plans)
    ]
    return {"pipeline": pipeline_state, "accounts": accounts, "daily_cap": x_poster.DAILY_CAP}


@app.get("/api/drafts", dependencies=[Depends(require_key)])
async def api_drafts(account: str = "", status: str = "pending", limit: int = 100):
    if account and account not in ACCOUNT_LABELS:
        raise HTTPException(400, "Unknown account.")
    if status not in {"pending", "posted", "skipped", ""}:
        raise HTTPException(400, "Unknown status.")
    drafts = await draft_store.list_drafts(account, status, max(1, min(limit, 300)))
    if status != "pending":
        return {"drafts": drafts}

    # Best first. The top few per account (as many as are left to post
    # today) are marked as picks; old drafts sink and are marked stale.
    now = datetime.now(timezone.utc)
    for d in drafts:
        d["rank"] = round(post_plan.rank(d, now), 1)
        d["stale"] = post_plan.is_stale(d, now)
        d["pick"] = False
    drafts.sort(key=lambda d: (d["stale"], -d["rank"]))
    remaining = {}
    for key in {d["account"] for d in drafts}:
        remaining[key] = (await _account_plan(key))["remaining_today"]
    for d in drafts:
        if not d["stale"] and remaining.get(d["account"], 0) > 0:
            d["pick"] = True
            remaining[d["account"]] -= 1
    return {"drafts": drafts}


# ── Draft images ──────────────────────────────────────────────────────────────
# Browsers cannot copy or share a picture from another site, so the dashboard
# loads it through here. Only a draft's own image is served, never any URL,
# and only from public addresses.

MAX_IMAGE_BYTES = 8 * 1024 * 1024


def _public_host(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    try:
        infos = socket.getaddrinfo(parsed.hostname, parsed.port or None, proto=socket.IPPROTO_TCP)
    except OSError:
        return False
    return all(ipaddress.ip_address(info[4][0]).is_global for info in infos)


async def _fetch_image(url: str) -> tuple[bytes, str]:
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                             "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=False) as client:
        for _ in range(4):
            if not await asyncio.to_thread(_public_host, url):
                raise HTTPException(400, "Image address is not allowed.")
            async with client.stream("GET", url, headers=headers) as res:
                if res.is_redirect:
                    url = urljoin(url, res.headers.get("location", ""))
                    continue
                if res.status_code != 200:
                    raise HTTPException(502, f"Image site answered {res.status_code}.")
                kind = res.headers.get("content-type", "").split(";")[0].strip().lower()
                if not kind.startswith("image/") or kind == "image/svg+xml":
                    raise HTTPException(502, "That link is not a picture.")
                data = bytearray()
                async for chunk in res.aiter_bytes():
                    data.extend(chunk)
                    if len(data) > MAX_IMAGE_BYTES:
                        raise HTTPException(502, "Image is too large.")
                return bytes(data), kind
    raise HTTPException(502, "Too many redirects.")


@app.get("/img/{draft_id}")
async def draft_image(draft_id: str):
    """
    No password, so <img> tags can load it: draft ids are random, and the
    picture is the article's own public share image.
    """
    draft = await draft_store.get_draft(draft_id)
    if not draft or not draft.get("image_url"):
        raise HTTPException(404, "No image for this draft.")
    data, kind = await _fetch_image(draft["image_url"])
    return Response(content=data, media_type=kind, headers={
        "Cache-Control": "public, max-age=86400",
        "X-Content-Type-Options": "nosniff",
    })


@app.post("/api/drafts/{draft_id}/skip", dependencies=[Depends(require_key)])
async def api_skip(draft_id: str):
    draft = await draft_store.update_draft(draft_id, status="skipped")
    if draft is None:
        raise HTTPException(404, "Draft not found.")
    return {"draft": draft}


@app.post("/api/drafts/{draft_id}/done", dependencies=[Depends(require_key)])
async def api_done(draft_id: str):
    """You posted it yourself (Open in X), so mark it as posted."""
    draft = await draft_store.update_draft(draft_id, status="posted")
    if draft is None:
        raise HTTPException(404, "Draft not found.")
    return {"draft": draft}


@app.post("/api/drafts/{draft_id}/restore", dependencies=[Depends(require_key)])
async def api_restore(draft_id: str):
    draft = await draft_store.update_draft(draft_id, status="pending")
    if draft is None:
        raise HTTPException(404, "Draft not found.")
    return {"draft": draft}


@app.post("/api/drafts/{draft_id}/post", dependencies=[Depends(require_key)])
async def api_post(draft_id: str):
    """Posts through the X API. Only works for accounts with X tokens (paid API)."""
    draft = await draft_store.get_draft(draft_id)
    if draft is None:
        raise HTTPException(404, "Draft not found.")
    if x_poster.account_mode(draft["account"]) == "off":
        raise HTTPException(400, "This account has no X API tokens. Use Open in X instead.")
    result = await draft_store.publish_draft(draft_id)
    if not result["ok"]:
        raise HTTPException(502, result["error"])
    return result


@app.post("/api/run", dependencies=[Depends(require_key)])
async def api_run():
    """Starts a cycle in the background. The dashboard watches /api/status for the end."""
    if pipeline_state["running"]:
        return {"started": False, "message": "A cycle is already running."}
    app.state.manual_run = asyncio.create_task(_run_pipeline_safely())
    return {"started": True, "message": "Cycle started."}


# ── Older endpoints ───────────────────────────────────────────────────────────

@app.get("/run-now", dependencies=[Depends(require_key)])
async def run_now():
    """Manually trigger news pipeline and wait for it."""
    await run_pipeline()
    return {"message": "News pipeline executed"}


@app.get("/news", dependencies=[Depends(require_key)])
async def get_news():
    return await get_all_news()
