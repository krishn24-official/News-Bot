"""
birthday_pipeline.py
─────────────────────
Handles:
- Anime characters (AniList + local DB)
- Voice actors (AniList + local DB)
- Hollywood actors (TMDb)
- On This Day events
"""

from dotenv import load_dotenv
load_dotenv()

import asyncio
import json
import os
from datetime import datetime

from app.services.birthday_fetcher import fetch_character_birthdays, fetch_staff_birthdays
from app.services.actor_birthday   import fetch_actor_birthdays_today
from app.services.on_this_day      import run_on_this_day_pipeline
from app.services.notifier         import send_telegram_message
from app.db                        import was_birthday_posted, mark_birthday_posted, get_characters_by_birthday


MONTHS = ["","January","February","March","April","May","June",
          "July","August","September","October","November","December"]

VA_DB_PATH        = os.path.join(os.path.dirname(__file__), "../../data/va_database.json")
CHARACTER_DB_PATH = os.path.join(os.path.dirname(__file__), "../../data/character_birthdays.json")

MAX_PER_TYPE = 3


# ── LOAD DATABASES ─────────────────────────────────────
def load_va_database():
    try:
        with open(VA_DB_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"⚠️ VA DB error: {e}")
        return []


def load_character_database():
    try:
        with open(CHARACTER_DB_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"⚠️ Character DB error: {e}")
        return []


# ── LOCAL FETCH ────────────────────────────────────────
def get_character_birthdays_today(month, day):
    characters = load_character_database()
    return [
        {
            "type": "character",
            "name": char.get("name", ""),
            "series": char.get("anime", ""),
            "favourites": char.get("popularity", 0),
            "birth_month": month,
            "birth_day": day,
        }
        for char in characters
        if char.get("birth_month") == month and char.get("birth_day") == day
    ]


def get_va_birthdays_today(month, day):
    vas = load_va_database()
    return [
        {
            "type": "staff",
            "name": va.get("name", ""),
            "series": "",
            "birth_month": month,
            "birth_day": day,
        }
        for va in vas
        if va.get("birth_month") == month and va.get("birth_day") == day
    ]


# ── CAPTION ───────────────────────────────────────────
def build_birthday_caption(person):
    name = person.get("name")
    series = person.get("series", "")
    month = person.get("birth_month")
    day = person.get("birth_day")

    month_name = MONTHS[month] if month else ""

    return f"""🎂 Happy Birthday, {name}!

From: {series}
📅 {month_name} {day}

One of anime’s most loved characters ✨

#Anime #Birthday"""


# ── PROCESS PERSON ────────────────────────────────────
async def process_person(person):
    name  = person.get("name", "")
    month = person.get("birth_month")
    day   = person.get("birth_day")

    # duplicate check
    if await was_birthday_posted(name, month, day):
        print(f"⏭ Already posted: {name}")
        return False

    caption = build_birthday_caption(person)

    success = await send_telegram_message(caption)
    if not success:
        print(f"❌ Failed: {name}")
        return False

    await mark_birthday_posted(name, month, day)
    print(f"✅ Posted: {name}")
    return True


# ── MAIN PIPELINE ─────────────────────────────────────
async def run_birthday_pipeline(month=None, day=None):

    now = datetime.now()
    month = month or now.month
    day   = day   or now.day

    print(f"\n🎂 Running Birthday Pipeline — {MONTHS[month]} {day}")

    char_count = 0
    va_count   = 0
    actor_count = 0

    # ── 1. AniList Characters ─────────────────────────
    print("\n── Anime Characters (AniList)...")
    # characters = await fetch_character_birthdays(month, day)
    characters = []  # DISABLED: AniList API calls
    print("🎂 AniList characters: 0 (disabled)")

    for char in characters[:MAX_PER_TYPE]:
        if await process_person(char):
            char_count += 1
        await asyncio.sleep(1)

    # ── 2. Local Characters (MongoDB + Local JSON) ────────────────
    print("\n── Anime Characters (MongoDB + Local DB)...")
    mongo_chars = await get_characters_by_birthday(month, day)
    local_json_chars = get_character_birthdays_today(month, day)
    
    # Combine both, prioritizing MongoDB
    local_chars = mongo_chars + [
        c for c in local_json_chars 
        if not any(mc["name"].lower() == c["name"].lower() for mc in mongo_chars)
    ]

    for char in local_chars:
        already = any(a.get("name","").lower() == char["name"].lower()
                      for a in characters)

        if already:
            continue

        # 🔥 ensure at least one character
        if char_count == 0:
            print("⚡ Forcing at least one local character")

        if await process_person(char):
            char_count += 1

        await asyncio.sleep(1)

    # ── 3. Voice Actors (AniList) ─────────────────────
    print("\n── Voice Actors (AniList)...")
    # anilist_vas = await fetch_staff_birthdays(month, day)
    anilist_vas = []  # DISABLED: AniList API calls
    print("🎂 Voice actors: 0 (disabled)")

    for va in anilist_vas[:MAX_PER_TYPE]:
        if await process_person(va):
            va_count += 1
        await asyncio.sleep(1)

    # ── 4. Local VAs ─────────────────────────────────
    print("\n── Voice Actors (Local DB)...")
    local_vas = get_va_birthdays_today(month, day)

    for va in local_vas:
        if await process_person(va):
            va_count += 1
        await asyncio.sleep(1)

    # ── 5. Hollywood Actors ──────────────────────────
    print("\n── Hollywood Actors (TMDb)...")
    # actors = await fetch_actor_birthdays_today(month, day)
    actors = []  # DISABLED: TMDb API calls
    print("🎬 Hollywood birthdays today: 0 (disabled)")

    for actor in actors[:MAX_PER_TYPE]:
        if await process_person(actor):
            actor_count += 1
        await asyncio.sleep(1)

    # ── 6. On This Day ───────────────────────────────
    print("\n── On This Day Events...")
    await run_on_this_day_pipeline(month, day)

    print(
        f"\n✅ Done:\n"
        f"Characters: {char_count}\n"
        f"Voice Actors: {va_count}\n"
        f"Hollywood Actors: {actor_count}"
    )