import httpx
import json
from datetime import datetime

ANILIST_URL = "https://graphql.anilist.co"

HEADERS_ANILIST = {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "User-Agent": "Mozilla/5.0"
}

# ── FETCH IMAGE FROM ANILIST USING ID ─────────────────────
async def fetch_anilist_image(anilist_id):
    query = """
    query ($id: Int) {
      Character(id: $id) {
        image { large }
      }
    }
    """
    try:
        async with httpx.AsyncClient() as client:
            r = await client.post(
                ANILIST_URL,
                json={"query": query, "variables": {"id": anilist_id}},
                headers=HEADERS_ANILIST
            )
            data = r.json()
            return data["data"]["Character"]["image"]["large"]
    except Exception as e:
        print("❌ AniList image fetch error:", e)
        return None


# ── LOAD LOCAL CHARACTERS (FIXED) ─────────────────────────
async def load_local_birthdays(month, day):
    try:
        with open("data/character_birthdays.json", "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        print("❌ Local DB error:", e)
        return []

    results = []

    for char in data:
        if char["birth_month"] == month and char["birth_day"] == day:

            image_url = char.get("image")

            # 🔥 FIX: Fetch image using anilist_id if missing
            if not image_url and char.get("anilist_id"):
                image_url = await fetch_anilist_image(char["anilist_id"])

            results.append({
                "type": "character",
                "name": char["name"],
                "image_url": image_url,
                "series": char["anime"],
                "favourites": char.get("popularity", 0),
                "birth_month": month,
                "birth_day": day,
                "source": "local"
            })

    print(f"📂 Local characters: {len(results)}")
    return results


# ── ANI LIST CHARACTER FETCH ─────────────────────────────
CHARACTER_QUERY = """
query ($birthday: String) {
  Page(page: 1, perPage: 10) {
    characters(birthday: $birthday) {
      name { full native }
      image { large }
      favourites
      dateOfBirth { month day year }
      media(perPage: 1, sort: POPULARITY_DESC) {
        nodes {
          title { english romaji }
        }
      }
    }
  }
}
"""

def _birthday_str(month, day):
    return f"{str(month).zfill(2)}-{str(day).zfill(2)}"


async def fetch_character_birthdays(month=None, day=None):
    now = datetime.now()
    month = month or now.month
    day = day or now.day

    async with httpx.AsyncClient() as client:
        res = await client.post(
            ANILIST_URL,
            json={"query": CHARACTER_QUERY, "variables": {"birthday": _birthday_str(month, day)}},
            headers=HEADERS_ANILIST
        )
        data = res.json()

    characters = []

    try:
        page = data.get("data", {}).get("Page", {})
        for char in page.get("characters", []):
            series = ""
            if char["media"]["nodes"]:
                node = char["media"]["nodes"][0]
                series = node["title"]["english"] or node["title"]["romaji"] or ""

            characters.append({
                "type": "character",
                "name": char["name"]["full"],
                "image_url": char["image"]["large"],
                "series": series,
                "favourites": char.get("favourites", 0),
                "birth_month": char["dateOfBirth"]["month"],
                "birth_day": char["dateOfBirth"]["day"],
                "source": "anilist"
            })
    except Exception as e:
        print("⚠️ Character parse error:", e)

    print(f"🎂 AniList characters: {len(characters)}")
    return characters


# ── STAFF (VOICE ACTORS) ────────────────────────────────
STAFF_QUERY = """
query ($birthday: String) {
  Page(page: 1, perPage: 10) {
    staff(birthday: $birthday) {
      name { full native }
      image { large }
      favourites
      primaryOccupations
      dateOfBirth { month day year }
      characters(perPage: 6) {
        nodes {
          name { full }
          image { large }
          media(perPage: 1) {
            nodes { title { english romaji } }
          }
        }
      }
    }
  }
}
"""

async def fetch_staff_birthdays(month=None, day=None):
    now = datetime.now()
    month = month or now.month
    day = day or now.day

    async with httpx.AsyncClient() as client:
        res = await client.post(
            ANILIST_URL,
            json={"query": STAFF_QUERY, "variables": {"birthday": _birthday_str(month, day)}},
            headers=HEADERS_ANILIST
        )
        data = res.json()

    staff_list = []

    try:
        for person in data["data"]["Page"]["staff"]:
            known_for = []
            grid_images = []

            for char in person["characters"]["nodes"][:6]:
                cname = char["name"]["full"]
                cimg = char["image"]["large"]

                series = ""
                if char["media"]["nodes"]:
                    series = char["media"]["nodes"][0]["title"]["english"] or ""

                known_for.append(f"{cname} - {series}" if series else cname)

                if cimg:
                    grid_images.append(cimg)

            staff_list.append({
                "type": "staff",
                "name": person["name"]["full"],
                "image_url": person["image"]["large"],
                "occupations": person.get("primaryOccupations", ["Voice Actor"]),
                "known_for": known_for,
                "grid_images": grid_images,
                "favourites": person.get("favourites", 0),
                "birth_month": person["dateOfBirth"]["month"],
                "birth_day": person["dateOfBirth"]["day"],
                "source": "anilist"
            })

    except Exception as e:
        print("⚠️ Staff parse error:", e)

    print(f"🎂 Voice actors: {len(staff_list)}")
    return staff_list


# ── FINAL MERGE (FIXED) ────────────────────────────────
async def fetch_all_birthdays(month=None, day=None):
    now = datetime.now()
    month = month or now.month
    day = day or now.day

    anilist_chars = await fetch_character_birthdays(month, day)
    local_chars   = await load_local_birthdays(month, day)
    staff         = await fetch_staff_birthdays(month, day)

    combined = anilist_chars + local_chars + staff

    combined.sort(key=lambda x: x.get("favourites", 0), reverse=True)

    print(f"🎯 Total birthdays: {len(combined)}")

    return combined