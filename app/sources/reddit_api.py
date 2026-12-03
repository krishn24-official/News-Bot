"""
Reddit access through the official API (free for small apps)
────────────────────────────────────────────────────────────
Reddit blocks unauthenticated requests to its .json pages from most servers
(HTTP 403). A registered app gets a token and reads through oauth.reddit.com.

Setup, once (free):
  1. Log in to Reddit, open https://www.reddit.com/prefs/apps
  2. "create another app" → type "script" → redirect uri http://localhost:8080
  3. Put the id under the app name and the secret in .env:
       REDDIT_CLIENT_ID=...
       REDDIT_CLIENT_SECRET=...
       REDDIT_USER_AGENT=ai-news-agent/1.0 by u/<your reddit username>

Without those, Reddit sources are skipped quietly instead of failing every cycle.
"""

import os
import time

import httpx
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = (os.getenv("REDDIT_CLIENT_ID") or "").strip()
CLIENT_SECRET = (os.getenv("REDDIT_CLIENT_SECRET") or "").strip()
USER_AGENT = (os.getenv("REDDIT_USER_AGENT") or "ai-news-agent/1.0").strip()

_token = {"value": "", "expires": 0.0}
_warned = False


def reddit_configured() -> bool:
    global _warned
    if CLIENT_ID and CLIENT_SECRET:
        return True
    if not _warned:
        print("ℹ️ Reddit sources off: set REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET (free, see app/sources/reddit_api.py)")
        _warned = True
    return False


async def _get_token(client: httpx.AsyncClient) -> str:
    if _token["value"] and time.time() < _token["expires"] - 60:
        return _token["value"]
    resp = await client.post(
        "https://www.reddit.com/api/v1/access_token",
        auth=(CLIENT_ID, CLIENT_SECRET),
        data={"grant_type": "client_credentials"},
        headers={"User-Agent": USER_AGENT},
    )
    resp.raise_for_status()
    data = resp.json()
    _token["value"] = data["access_token"]
    _token["expires"] = time.time() + float(data.get("expires_in", 3600))
    return _token["value"]


async def reddit_get(path: str, params: dict | None = None) -> dict | None:
    """GET an API path such as '/r/programming/hot'. Returns the JSON, or None on failure."""
    if not reddit_configured():
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            token = await _get_token(client)
            resp = await client.get(
                f"https://oauth.reddit.com{path}",
                params={**(params or {}), "raw_json": 1},
                headers={"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT},
            )
        if resp.status_code == 401:
            _token["value"] = ""
        if resp.status_code != 200:
            print(f"⚠️ Reddit API {resp.status_code} for {path}")
            return None
        return resp.json()
    except Exception as e:
        print(f"⚠️ Reddit API failed for {path}: {e!r}")
        return None
