"""
X (Twitter) poster
──────────────────
Posts through the official X API v2 with one developer app (TWITTER_API_KEY /
TWITTER_API_SECRET) and one user access token pair per X account.

Per account (ACCOUNT is ANIME, HOLLYWOOD, INDIAN, DEV, INDIA_NEWS):
  X_ACCESS_TOKEN_<ACCOUNT>, X_ACCESS_SECRET_<ACCOUNT>   from scripts/x_login.py
  X_HANDLE_<ACCOUNT>        shown on the Telegram button, e.g. Aniverse_007
  X_MODE_<ACCOUNT>          off | approve | auto   (default: approve when tokens exist)

  X_HASHTAGS_<ACCOUNT>      true to add a hashtag to this account's posts

Global:
  X_DAILY_CAP               hard max of API posts per account per day (IST)
                            (default: X_POSTS_PER_DAY, which is 4)
  X_MIN_GAP_MINUTES         minutes between posts (default 150, see post_plan)
  X_HASHTAGS                true to add hashtags on every account (default false).
                            X's ranking does not use hashtags, and stacks of
                            them look like spam.
  X_INCLUDE_LINKS           true to keep source links in posts (default false).
                            X shows link posts to fewer people and bills them
                            at a much higher rate than plain posts.
"""

import asyncio
import os
import re
from datetime import datetime, timedelta, timezone

from app.config import TWITTER_API_KEY, TWITTER_API_SECRET
from app.services import post_plan

ACCOUNTS = ["anime", "hollywood", "indian", "dev", "india_news"]

DAILY_CAP = int(os.getenv("X_DAILY_CAP") or post_plan.POSTS_PER_DAY)
MIN_GAP_MINUTES = post_plan.MIN_GAP_MINUTES
INCLUDE_LINKS = os.getenv("X_INCLUDE_LINKS", "false").strip().lower() == "true"

_clients: dict = {}

URL_RE = re.compile(r"https?://\S+")


def _env(name: str, account: str) -> str:
    return (os.getenv(f"{name}_{account.upper()}") or "").strip()


def has_credentials(account: str) -> bool:
    return bool(
        TWITTER_API_KEY and TWITTER_API_SECRET
        and _env("X_ACCESS_TOKEN", account) and _env("X_ACCESS_SECRET", account)
    )


def account_mode(account: str) -> str:
    """off: copy-paste drafts only. approve: Telegram button posts. auto: posts directly."""
    if not has_credentials(account):
        return "off"
    mode = _env("X_MODE", account).lower()
    return mode if mode in {"off", "approve", "auto"} else "approve"


def hashtags_enabled(account: str) -> bool:
    value = _env("X_HASHTAGS", account) or os.getenv("X_HASHTAGS", "")
    return value.strip().lower() == "true"


def account_handle(account: str) -> str:
    return _env("X_HANDLE", account).lstrip("@") or account


def _client(account: str):
    if account not in _clients:
        import tweepy
        _clients[account] = tweepy.Client(
            consumer_key=TWITTER_API_KEY,
            consumer_secret=TWITTER_API_SECRET,
            access_token=_env("X_ACCESS_TOKEN", account),
            access_token_secret=_env("X_ACCESS_SECRET", account),
        )
    return _clients[account]


# ── Daily cap and spacing ────────────────────────────────────────────────────
# Counted from the posted drafts in the draft store (MongoDB), the same data
# the dashboard's posting plan uses. A local file would be wiped every time
# Render restarts the server, and the cap with it.

async def _posted_times(account: str) -> list[datetime]:
    from app.services import draft_store
    since = datetime.now(timezone.utc) - timedelta(hours=30)
    recent = await draft_store.recent_drafts(account, since)
    return [t for t in (draft_store.posted_time(d) for d in recent) if t]


def _today_count(times: list[datetime]) -> int:
    """Posts since midnight India time, the day the posting plan uses."""
    day_start = post_plan.now_ist().replace(hour=0, minute=0, second=0, microsecond=0)
    return sum(1 for t in times if t >= day_start)


async def posts_today(account: str) -> int:
    return _today_count(await _posted_times(account))


async def can_autopost(account: str) -> tuple[bool, str]:
    if account_mode(account) != "auto":
        return False, "account is not in auto mode"
    times = await _posted_times(account)
    if _today_count(times) >= DAILY_CAP:
        return False, f"daily cap of {DAILY_CAP} reached"
    if times:
        gap = (datetime.now(timezone.utc) - max(times)).total_seconds() / 60
        if gap < MIN_GAP_MINUTES:
            return False, f"last post was {gap:.0f} min ago (gap is {MIN_GAP_MINUTES})"
    if not post_plan.in_window(account):
        return False, "outside this account's posting hours"
    return True, ""


# ── Text preparation ─────────────────────────────────────────────────────────

def prepare_for_x(tweets: list[str]) -> list[str]:
    """Strip links unless X_INCLUDE_LINKS is on, and drop posts that were only a link."""
    if INCLUDE_LINKS:
        return [t for t in tweets if t.strip()]
    cleaned = []
    for tweet in tweets:
        text = URL_RE.sub("", tweet)
        text = re.sub(r"[ \t]+\n", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        if not text:
            continue
        # A post that only introduced its link ("Full ranked list:") says nothing without it
        if text != tweet.strip():
            words = len(text.split())
            if words < 2 or (text.endswith(":") and words <= 6):
                continue
        cleaned.append(text)
    return cleaned


# ── Posting ──────────────────────────────────────────────────────────────────

def _post_sync(account: str, tweets: list[str]) -> tuple[list[str], str]:
    """Returns the ids posted and an error. A thread can fail halfway, so both may be set."""
    client = _client(account)
    ids: list[str] = []
    reply_to = None
    for text in tweets:
        try:
            response = client.create_tweet(text=text, in_reply_to_tweet_id=reply_to)
        except Exception as e:
            return ids, f"{type(e).__name__}: {e}"[:300]
        reply_to = response.data["id"]
        ids.append(reply_to)
    return ids, ""


async def post_to_x(account: str, tweets: list[str] | str) -> dict:
    """
    Posts one tweet, or a thread when given a list. Returns
    {"ok": bool, "url": str, "error": str}. Counts toward the daily cap.
    """
    if isinstance(tweets, str):
        tweets = [tweets]
    tweets = prepare_for_x(tweets)

    if not tweets:
        return {"ok": False, "url": "", "error": "nothing left to post after removing links"}
    if not has_credentials(account):
        return {"ok": False, "url": "", "error": f"no X tokens for '{account}'"}
    if await posts_today(account) >= DAILY_CAP:
        return {"ok": False, "url": "", "error": f"daily cap of {DAILY_CAP} reached"}

    ids, error = await asyncio.to_thread(_post_sync, account, tweets)
    if not ids:
        print(f"❌ X post failed for {account}: {error}")
        return {"ok": False, "url": "", "error": error}

    url = f"https://x.com/{account_handle(account)}/status/{ids[0]}"
    if error:
        print(f"⚠️ Thread stopped after {len(ids)}/{len(tweets)} posts on {account}: {error}")
        return {"ok": True, "url": url, "error": f"only {len(ids)} of {len(tweets)} posts went out: {error}"}
    print(f"🐦 Posted to X as @{account_handle(account)}: {url}")
    return {"ok": True, "url": url, "error": ""}
