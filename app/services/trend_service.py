"""
Trend Service
─────────────
Decides whether an entity is genuinely "trending" (multiple independent
sources talking about the same specific thing in a short window) vs.
just "mentioned once." Also gates how often we're allowed to fire the
expensive deep-dive enrichment for the same entity.
"""

from datetime import datetime, timedelta, timezone

from app.db import count_recent_distinct_sources, get_last_deepdive

# Tune these as you see how noisy your sources are.
TREND_WINDOW_HOURS = 2          # look-back window for velocity
TREND_MIN_SOURCES = 3           # distinct sources required to count as "trending"
DEEPDIVE_COOLDOWN_HOURS = 6     # don't re-deep-dive the same entity within this window


async def is_trending(entity_key: str) -> bool:
    since = datetime.now(timezone.utc) - timedelta(hours=TREND_WINDOW_HOURS)
    distinct_sources = await count_recent_distinct_sources(entity_key, since)
    return distinct_sources >= TREND_MIN_SOURCES


async def can_deepdive(entity_key: str) -> bool:
    last = await get_last_deepdive(entity_key)
    if last is None:
        return True
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - last >= timedelta(hours=DEEPDIVE_COOLDOWN_HOURS)
