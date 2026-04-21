"""
birthday_pipeline.py
─────────────────────
Unified pipeline for:
  1. Anime character birthdays   → AniList API + local DB (with AniList ID lookup)
  2. Voice actor birthdays       → AniList API + va_database.json
  3. Hollywood actor birthdays   → TMDb API
  4. On This Day events          → on_this_day.json
"""

from dotenv import load_dotenv
load_dotenv()

import asyncio
import httpx
import json
import os
from datetime import datetime

from app.services.birthday_fetcher  import fetch_character_birthdays, fetch_staff_birthdays
from app.services.actor_birthday    import fetch_actor_birthdays_today
from app.services.on_this_day       import run_on_this_day_pipeline
from app.services.notifier          import send_telegram_message
from app.db                         import was_birthday_posted, mark_birthday_posted


MONTHS = ["","January","February","March","April","May","June",
          "July","August","September","October","November","December"]

VA_DB_PATH        = os.path.join(os.path.dirname(__file__), "../../data/va_database.json")
CHARACTER_DB_PATH = os.path.join(os.path.dirname(__file__), "../../data/character_birthdays.json")

MAX_PER_TYPE = 3


def load_va_database() -> list[dict]:
    try:
        with open(VA_DB_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"⚠️ VA database load error: {e}")
        return []


def load_character_database() -> list[dict]:
    try:
        with open(CHARACTER_DB_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"⚠️ Character database load error: {e}")
        return []


async def fetch_anilist_image(anilist_id: int) -> str:
    """
    Fetches the real image URL from AniList for a character or staff by ID.
    Returns empty string on failure.
    """
    if not anilist_id:
        return ""
    query = """
    query ($id: Int) {
      Character(id: $id) {
        image { large }
      }
    }
    """
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(
                "https://graphql.anilist.co",
                json={"query": query, "variables": {"id": anilist_id}},
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "User-Agent": "Mozilla/5.0",
                }
            )
            if r.status_code == 200:
                data = r.json()
                return data["data"]["Character"]["image"]["large"] or ""
    except Exception as e:
        print(f"⚠️ AniList image fetch error for ID {anilist_id}: {e}")
    return ""


async def search_anilist_entity_image(entity_type: str, name: str) -> str:
    if not name:
        return ""
    query = f"""
    query ($search: String) {{
      {entity_type}(search: $search) {{
        image {{ large }}
      }}
    }}
    """
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(
                "https://graphql.anilist.co",
                json={"query": query, "variables": {"search": name}},
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "User-Agent": "Mozilla/5.0",
                }
            )
            if r.status_code == 200:
                data = r.json()
                entity_data = data.get("data", {}).get(entity_type)
                if entity_data and entity_data.get("image"):
                    return entity_data["image"].get("large", "") or ""
    except Exception as e:
        print(f"⚠️ AniList search error for {entity_type} '{name}': {e}")
    return ""


async def search_anilist_character_image(name: str) -> str:
    if not name:
        return ""
    image = await search_anilist_entity_image("Character", name)
    if image:
        return image
    short_name = name.split()[0] if name.split() else ""
    if short_name and short_name != name:
        return await search_anilist_entity_image("Character", short_name)
    return ""


async def search_anilist_staff_image(name: str) -> str:
    if not name:
        return ""
    image = await search_anilist_entity_image("Staff", name)
    if image:
        return image
    short_name = name.split()[0] if name.split() else ""
    if short_name and short_name != name:
        return await search_anilist_entity_image("Staff", short_name)
    return ""


def extract_known_for_characters(known_for: list[str]) -> list[str]:
    characters = []
    for item in known_for:
        if not item or not isinstance(item, str):
            continue
        name_part = item.split(" - ", 1)[0].strip()
        if name_part:
            characters.append(name_part)
    return characters


def get_va_birthdays_today(month: int, day: int) -> list[dict]:
    vas = load_va_database()
    return [
        {
            **va,
            "type": "staff",
            "series": "",
            "occupations": ["Voice Actor"],
            "image_url": va.get("image_url", ""),
            "anilist_id": va.get("anilist_id"),
            "grid_images": [],
            "known_for": va.get("known_for", []),
            "source": "local"
        }
        for va in vas
        if va.get("birth_month") == month and va.get("birth_day") == day
    ]


def get_character_birthdays_today(month: int, day: int) -> list[dict]:
    """Returns characters from local DB born on month/day."""
    characters = load_character_database()
    return [
        {
            "type":        "character",
            "name":        char.get("name", ""),
            "series":      char.get("anime", ""),
            "image_url":   "",   # will be fetched via AniList ID below
            "anilist_id":  char.get("anilist_id"),
            "favourites":  char.get("popularity", 0),
            "birth_month": month,
            "birth_day":   day,
            "birth_year":  char.get("birth_year"),
            "grid_images": [],
            "source":      "local",
        }
        for char in characters
        if char.get("birth_month") == month and char.get("birth_day") == day
    ]


def build_birthday_caption(person: dict) -> str:
    name = person.get("name")
    series = person.get("series", "")
    month = person.get("birth_month")
    day = person.get("birth_day")

    MONTHS = ["January","February","March","April","May","June",
              "July","August","September","October","November","December"]

    month_name = MONTHS[month-1] if month else ""

    return f"""🎂 Happy Birthday, {name}!\n\nFrom: {series}\n📅 {month_name} {day}\n\nOne of anime’s most loved characters ✨\n\n#Anime #Birthday"""


async def process_person(person: dict) -> bool:
    name  = person.get("name", "")
    month = person.get("birth_month", datetime.now().month)
    day   = person.get("birth_day", datetime.now().day)

    # Dedup check
    if await was_birthday_posted(name, month, day):
        print(f"⏭ Already posted birthday for {name} this year")
        return False

    # Build caption
    caption = build_birthday_caption(person)

    print(f"📝 Caption for {name}:\n{caption[:120]}...")

    send_success = await send_telegram_message(caption)
    if not send_success:
        print(f"❌ Failed to send birthday for {name}")
        return False

    await mark_birthday_posted(name, month, day)
    print(f"✅ Birthday posted: {name}")

    return True


async def run_birthday_pipeline(month: int = None, day: int = None):
    now   = datetime.now()
    month = month or now.month
    day   = day   or now.day

    print(f"\nRunning Birthday Pipeline — {MONTHS[month]} {day}")

    # 1. Anime characters (AniList API)
    print("\n── Anime Characters (AniList)...")
    characters = await fetch_character_birthdays(month, day)
    char_count = 0
    for char in characters[:MAX_PER_TYPE]:
        success = await process_person(char)
        if success:
            char_count += 1
        await asyncio.sleep(2)

    # 2. Anime characters (Local DB — fills gaps AniList misses)
    print("\n── Anime Characters (Local DB)...")
    local_chars = get_character_birthdays_today(month, day)
    for char in local_chars:
        already = any(a.get("name", "").lower() == char["name"].lower()
                      for a in characters)
        if already:
            continue
        success = await process_person(char)
        if success:
            char_count += 1
        await asyncio.sleep(2)

    # 3. Voice actors (AniList)
    print("\n── Voice Actors (AniList)...")
    anilist_vas = await fetch_staff_birthdays(month, day)
    va_count = 0
    for va in anilist_vas[:MAX_PER_TYPE]:
        success = await process_person(va)
        if success:
            va_count += 1
        await asyncio.sleep(2)

    # 4. Voice actors (Local VA DB)
    print("\n── Voice Actors (Local DB)...")
    local_vas = get_va_birthdays_today(month, day)
    for va in local_vas[:MAX_PER_TYPE]:
        already = any(a.get("name", "").lower() == va["name"].lower()
                      for a in anilist_vas)
        if already:
            continue
        success = await process_person(va)
        if success:
            va_count += 1
        await asyncio.sleep(2)

    # 5. Hollywood actors (TMDb)
    print("\n── Hollywood Actors (TMDb)...")
    actors      = await fetch_actor_birthdays_today(month, day)
    actor_count = 0
    for actor in actors[:MAX_PER_TYPE]:
        success = await process_person(actor)
        if success:
            actor_count += 1
        await asyncio.sleep(2)

    # 6. On This Day events
    print("\n── On This Day Events...")
    await run_on_this_day_pipeline(month, day)

    print(
        f"\n✅ Birthday Pipeline Done:\n"
        f"   Characters: {char_count}\n"
        f"   Voice Actors: {va_count}\n"
        f"   Hollywood Actors: {actor_count}"
    )