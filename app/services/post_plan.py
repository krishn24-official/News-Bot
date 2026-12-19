"""
Posting plan
────────────
X ranks one strong post above several in a row, and a new post gets its push
in its first 2 hours. So each account posts a few times a day, spaced out,
while its readers are awake. This module says when the next post should go
out; the dashboard shows it, and auto mode waits for it.

All times are India time (IST). Per account, in the environment:
  X_WINDOWS_<ACCOUNT>   best hours, e.g. "8-10,19-23" (23 means until 11 pm)
Global:
  X_POSTS_PER_DAY       posts per account per day (default 4)
  X_MIN_GAP_MINUTES     minutes between two posts (default 150)
  DRAFTS_PER_DAY        drafts written per account per day (default 10). Each
                        draft costs Groq calls, and you only post a few.
  TRENDING_EXTRA_PER_DAY  extra drafts per account per day for stories that
                        match a current trend, once DRAFTS_PER_DAY is used up
                        (default 5)
"""

import os
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30), "IST")

POSTS_PER_DAY = int(os.getenv("X_POSTS_PER_DAY", "4"))
MIN_GAP_MINUTES = int(os.getenv("X_MIN_GAP_MINUTES", "150"))
DRAFTS_PER_DAY = int(os.getenv("DRAFTS_PER_DAY", "10"))
TRENDING_EXTRA_PER_DAY = int(os.getenv("TRENDING_EXTRA_PER_DAY", "5"))

# Indian readers: morning commute, lunch, evening. US-heavy niches (anime,
# Hollywood, tech): US morning and evening, which is IST evening and early morning.
DEFAULT_WINDOWS = {
    "indian": "8-10,13-14,19-23",
    "india_news": "8-10,13-14,19-23",
    "anime": "6-9,18-23",
    "hollywood": "6-9,18-23",
    "dev": "9-11,18-23",
}

# Drafts older than this are past their push on X. Anything older than 48 h
# is not shown in For You at all.
STALE_HOURS = 30


def windows(account: str) -> list[tuple[int, int]]:
    raw = os.getenv(f"X_WINDOWS_{account.upper()}") or DEFAULT_WINDOWS.get(account, "8-23")
    out = []
    for part in raw.split(","):
        try:
            start, end = (int(x) for x in part.strip().split("-"))
        except ValueError:
            continue
        if 0 <= start < end <= 24:
            out.append((start, end))
    return sorted(out) or [(8, 23)]


def now_ist() -> datetime:
    return datetime.now(IST)


def in_window(account: str, when: datetime | None = None) -> bool:
    when = (when or now_ist()).astimezone(IST)
    hour = when.hour + when.minute / 60
    return any(start <= hour < end for start, end in windows(account))


def next_slot(account: str, earliest: datetime) -> datetime:
    """The first moment at or after `earliest` that falls inside a posting window."""
    earliest = earliest.astimezone(IST)
    day = earliest.replace(hour=0, minute=0, second=0, microsecond=0)
    for offset in range(3):
        base = day + timedelta(days=offset)
        for start, end in windows(account):
            open_at, close_at = base + timedelta(hours=start), base + timedelta(hours=end)
            if earliest < close_at:
                return max(earliest, open_at)
    return earliest


def plan(account: str, posted: list[datetime]) -> dict:
    """
    posted: when this account's recent posts went out.
    Returns what the dashboard shows: posts today, the next good time, and
    whether now is that time.
    """
    now = now_ist()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today = [t for t in posted if t.astimezone(IST) >= today_start]
    last = max(posted) if posted else None

    earliest, reason = now, ""
    if last and last + timedelta(minutes=MIN_GAP_MINUTES) > now:
        earliest = last + timedelta(minutes=MIN_GAP_MINUTES)
        mins = int((now - last).total_seconds() // 60)
        reason = f"Last post was {mins} min ago. Give it {MIN_GAP_MINUTES} min to collect likes first."
    if len(today) >= POSTS_PER_DAY:
        earliest = max(earliest, today_start + timedelta(days=1))
        reason = f"{POSTS_PER_DAY} posts today already. More posts split your reach."
    slot = next_slot(account, earliest)
    post_now = slot <= now + timedelta(minutes=1)
    if not post_now and not reason:
        reason = "Your readers are mostly offline now. Posts get their push in the first 2 hours."

    return {
        "posts_today": len(today),
        "per_day": POSTS_PER_DAY,
        "remaining_today": max(0, POSTS_PER_DAY - len(today)),
        "last_posted_at": last.isoformat() if last else None,
        "next_slot_at": slot.isoformat(),
        "post_now": post_now,
        "reason": "" if post_now else reason,
        "windows": [f"{s}-{e}" for s, e in windows(account)],
        "gap_minutes": MIN_GAP_MINUTES,
    }


def rank(draft: dict, now: datetime | None = None) -> float:
    """Higher is better: a draft's own quality score, minus how old it is."""
    now = now or datetime.now(timezone.utc)
    try:
        created = datetime.fromisoformat(draft["created_at"])
    except (KeyError, TypeError, ValueError):
        return 0.0
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    hours = max(0.0, (now - created).total_seconds() / 3600)
    return float(draft.get("score") or 50) - 2.5 * hours


def is_stale(draft: dict, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    try:
        created = datetime.fromisoformat(draft["created_at"])
    except (KeyError, TypeError, ValueError):
        return False
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return now - created > timedelta(hours=STALE_HOURS)
