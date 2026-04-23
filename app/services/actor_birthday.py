"""
actor_birthday.py
──────────────────
Fetches Hollywood actor birthdays from TMDb API.
Get your free API key at: https://www.themoviedb.org/settings/api
"""

import httpx
import os
from datetime import datetime


# TMDB_API_KEY  = os.getenv("TMDB_API_KEY")
from app.config import TMDB_API_KEY
TMDB_BASE_URL = "https://api.themoviedb.org/3"
TMDB_IMG_URL  = "https://image.tmdb.org/t/p/w500"

# ── Verified TMDb Person IDs ───────────────────────────────────────────────────
# Verify any ID at: https://www.themoviedb.org/person/{ID}
TRACKED_ACTORS = [
    {"id": 3223,    "name": "Robert Downey Jr.",   "nickname": "RDJ / Iron Man"},
    {"id": 16828,   "name": "Chris Evans",          "nickname": "Captain America"},
    {"id": 74568,   "name": "Chris Hemsworth",      "nickname": "Thor"},
    {"id": 103,     "name": "Scarlett Johansson",   "nickname": "Black Widow"},
    {"id": 71580,   "name": "Jeremy Renner",        "nickname": "Hawkeye"},
    {"id": 124049,  "name": "Mark Ruffalo",          "nickname": "Hulk"},
    {"id": 37625,   "name": "Benedict Cumberbatch", "nickname": "Doctor Strange"},
    {"id": 1136406, "name": "Tom Holland",           "nickname": "Spider-Man"},
    {"id": 505710,  "name": "Zendaya",               "nickname": "MJ"},          # fixed
    {"id": 6968,    "name": "Tom Hiddleston",        "nickname": "Loki"},
    {"id": 172069,  "name": "Chadwick Boseman",      "nickname": "Black Panther"}, # fixed
    {"id": 17604,   "name": "Vin Diesel",            "nickname": "Dominic Toretto"},
    {"id": 18918,   "name": "Dwayne Johnson",        "nickname": "The Rock"},
    {"id": 31,      "name": "Tom Hanks",             "nickname": "Hollywood Legend"},
    {"id": 6193,    "name": "Ryan Reynolds",         "nickname": "Deadpool"},
    {"id": 2232,    "name": "Will Smith",            "nickname": "Fresh Prince"},
    {"id": 287,     "name": "Brad Pitt",             "nickname": "Brad Pitt"},
    {"id": 1813,    "name": "Morgan Freeman",        "nickname": "Morgan Freeman"},
    {"id": 138,     "name": "Keanu Reeves",          "nickname": "John Wick"},
    {"id": 192,     "name": "Cate Blanchett",        "nickname": "Hela / Galadriel"},
    {"id": 1283,    "name": "Gal Gadot",             "nickname": "Wonder Woman"},
    {"id": 56323,   "name": "Jason Momoa",           "nickname": "Aquaman"},
    {"id": 21684,   "name": "Henry Cavill",          "nickname": "Superman"},
    {"id": 10863,   "name": "Ben Affleck",           "nickname": "Batman"},
    {"id": 234352,  "name": "Margot Robbie",         "nickname": "Harley Quinn"},  # fixed
    {"id": 6161,    "name": "Joaquin Phoenix",       "nickname": "Joker"},
    {"id": 1331,    "name": "Tobey Maguire",         "nickname": "OG Spider-Man"},
    {"id": 37221,   "name": "Andrew Garfield",       "nickname": "Amazing Spider-Man"},
    {"id": 2524,    "name": "Samuel L. Jackson",     "nickname": "Nick Fury"},
    {"id": 12835,   "name": "Paul Rudd",             "nickname": "Ant-Man"},
    {"id": 90633,   "name": "Brie Larson",           "nickname": "Captain Marvel"},
    {"id": 74,      "name": "Christian Bale",        "nickname": "Batman / Gorr"},
    {"id": 57755,   "name": "Ezra Miller",           "nickname": "The Flash"},     # fixed
    {"id": 2038271, "name": "Simu Liu",              "nickname": "Shang-Chi"},     # fixed
    {"id": 3,       "name": "Leonardo DiCaprio",     "nickname": "Leo"},
    {"id": 64,      "name": "Gary Oldman",           "nickname": "Commissioner Gordon"},
]


async def get_actor_details(actor_id: int) -> dict | None:
    if not TMDB_API_KEY:
        return None
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.get(
                f"{TMDB_BASE_URL}/person/{actor_id}",
                params={
                    "api_key":            TMDB_API_KEY,
                    "append_to_response": "movie_credits"
                }
            )
            r.raise_for_status()
            return r.json()
    except Exception as e:
        print(f"❌ TMDb error for {actor_id}: {str(e) or type(e).__name__}")
        return None


async def fetch_actor_birthdays_today(month: int = None, day: int = None) -> list[dict]:
    if not TMDB_API_KEY:
        print("⚠️ TMDB_API_KEY not set — skipping Hollywood birthdays")
        return []

    now   = datetime.now()
    month = month or now.month
    day   = day   or now.day
    born_today = []

    for actor_info in TRACKED_ACTORS:
        details = await get_actor_details(actor_info["id"])
        if not details:
            continue

        birthday_str = details.get("birthday", "")
        if not birthday_str:
            continue

        try:
            bday = datetime.strptime(birthday_str, "%Y-%m-%d")
        except ValueError:
            continue

        if bday.month == month and bday.day == day:
            # Get top 5 known movies
            movies = []
            if details.get("movie_credits", {}).get("cast"):
                sorted_movies = sorted(
                    details["movie_credits"]["cast"],
                    key=lambda x: x.get("popularity", 0),
                    reverse=True
                )
                movies = [m["title"] for m in sorted_movies[:5] if m.get("title")]

            profile = details.get("profile_path", "")
            born_today.append({
                "type":        "actor",
                "name":        details.get("name", actor_info["name"]),
                "nickname":    actor_info.get("nickname", ""),
                "image_url":   f"{TMDB_IMG_URL}{profile}" if profile else "",
                "known_for":   movies,
                "grid_images": [],   # filled later by get_actor_movie_posters
                "birth_month": bday.month,
                "birth_day":   bday.day,
                "birth_year":  bday.year,
                "popularity":  details.get("popularity", 0),
                "tmdb_id":     actor_info["id"],
            })
            print(f"🎂 Actor birthday: {details.get('name')} — {birthday_str}")

    born_today.sort(key=lambda x: x["popularity"], reverse=True)
    print(f"🎬 Hollywood birthdays today: {len(born_today)}")
    return born_today


async def get_actor_movie_posters(actor_id: int, limit: int = 6) -> list[str]:
    """Returns movie poster URLs for actor's top movies — used in grid poster."""
    details = await get_actor_details(actor_id)
    if not details or not details.get("movie_credits"):
        return []

    sorted_movies = sorted(
        details["movie_credits"].get("cast", []),
        key=lambda x: x.get("popularity", 0),
        reverse=True
    )

    urls = []
    for movie in sorted_movies:
        poster = movie.get("poster_path", "")
        if poster:
            urls.append(f"{TMDB_IMG_URL}{poster}")
        if len(urls) >= limit:
            break
    return urls