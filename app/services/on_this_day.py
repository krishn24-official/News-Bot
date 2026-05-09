import json
import os
import re
from datetime import datetime

from app.services.notifier import send_telegram_message
from app.db import was_event_posted, mark_event_posted


# ── PATH SETUP (FIXED) ──────────────────────────────────
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../data"))
DATA_PATH = os.path.join(BASE_DIR, "on_this_day.json")


# ── LOAD EVENTS ─────────────────────────────────────────
def load_events():
    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"❌ Failed to load events: {e}")
        return []





# ── CAPTION ────────────────────────────────────────────
def get_years_text(year):
    if not isinstance(year, int):
        return ""

    diff = datetime.now().year - year

    if diff == 0:
        return "This year"
    elif diff == 1:
        return "1 year ago today"
    return f"{diff} years ago today"


def strip_urls(text):
    if not isinstance(text, str):
        return ""
    return re.sub(r"https?://\S+|www\.\S+", "", text).strip()


def build_caption(event, hashtags):
    title = strip_urls(event.get("title"))
    desc = strip_urls(event.get("description", ""))
    year = event.get("year")

    if not title:
        return None

    years_text = get_years_text(year)
    header = f"📅 {years_text} — {title}" if years_text else f"📅 {title}"

    return f"{header}\n\n{desc}\n\n{hashtags}"


# ── MAIN PIPELINE ──────────────────────────────────────
async def run_on_this_day_pipeline(month=None, day=None):

    now = datetime.now()
    month = month or now.month
    day = day or now.day

    print(f"\n📅 Running On This Day Pipeline for {month}/{day}...")

    all_events = load_events()

    today_events = [
        e for e in all_events
        if e.get("month") == month and e.get("day") == day
    ]

    if not today_events:
        print("📭 No events today")
        return

    milestone_years = {1, 2, 3, 5, 10, 15, 20, 25, 30, 40, 50}
    current_year = datetime.now().year

    milestone_events = [
        e for e in today_events
        if isinstance(e.get("year"), int)
        and (current_year - e["year"]) in milestone_years
    ]

    # fallback if no milestone
    if not milestone_events:
        milestone_events = sorted(
            today_events,
            key=lambda x: x.get("year", 0),
            reverse=True
        )[:2]

    print(f"📅 Events today: {len(today_events)} total, {len(milestone_events)} selected")

    sent = 0

    for event in milestone_events[:3]:

        title = event.get("title")
        if not title:
            continue

        print("🔎 Checking event:", title)

        # 🔥 DUPLICATE CHECK
        if await was_event_posted(title, event.get("year", 0)):
            print(f"⏭ Already posted: {title}")
            continue

        print(f"\n── {title} ({event.get('year')})")

        hashtags = event.get("hashtags", "#Entertainment #OnThisDay")
        if "#OnThisDay" not in hashtags:
            hashtags += " #OnThisDay"

        caption = build_caption(event, hashtags)
        if not caption:
            continue

        print(f"📝 {caption[:120]}...")

        send_success = await send_telegram_message(caption)
        if not send_success:
            print(f"❌ Failed to send event: {title}")
            continue

        # ✅ Save posted event
        await mark_event_posted(title, event.get("year", 0))

        print("💾 Saved event in DB:", title)

        sent += 1

    print(f"✅ Done — {sent} events sent")