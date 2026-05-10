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
# async def fetch_anilist_image(anilist_id):
#     query = """
#     query ($id: Int) {
#       Character(id: $id) {
#         image { large }
#       }
#     }
#     """
#     try:
#         async with httpx.AsyncClient(timeout=30) as client:
#             r = await client.post(
#                 ANILIST_URL,
#                 json={"query": query, "variables": {"id": anilist_id}},
#                 headers=HEADERS_ANILIST
#             )
#             data = r.json()
#             return data["data"]["Character"]["image"]["large"]
#     except Exception as e:
#         print("❌ AniList image fetch error:", e)
#         return None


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
            # if not image_url and char.get("anilist_id"):
            #     image_url = await fetch_anilist_image(char["anilist_id"])

            results.append({
                "type": "character",
                "name": char["name"],
                # "image_url": image_url,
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
      # image { large }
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

    async with httpx.AsyncClient(timeout=30) as client:
        res = await client.post(
            ANILIST_URL,
            json={"query": CHARACTER_QUERY, "variables": {"birthday": _birthday_str(month, day)}},
            headers=HEADERS_ANILIST
        )
        try:
            data = res.json()
        except:
            data = None

    characters = []

    try:
        if not data or not isinstance(data, dict):
            print("⚠️ AniList API returned invalid data")
            return characters
            
        page = (data.get("data") or {}).get("Page") or {}
        for char in page.get("characters", []):
            if not char or not isinstance(char, dict):
                continue
                
            series = ""
            media_data = char.get("media", {})
            if media_data and isinstance(media_data, dict):
                media_nodes = media_data.get("nodes", [])
                if media_nodes and isinstance(media_nodes, list) and len(media_nodes) > 0:
                    node = media_nodes[0]
                    if node and isinstance(node, dict):
                        title_data = node.get("title", {})
                        if title_data:
                            series = title_data.get("english") or title_data.get("romaji") or ""

            char_name = char.get("name", {}).get("full", "") if char.get("name") else ""
            # char_image = char.get("image", {}).get("large", "") if char.get("image") else ""
            char_month = char.get("dateOfBirth", {}).get("month") if char.get("dateOfBirth") else None
            char_day = char.get("dateOfBirth", {}).get("day") if char.get("dateOfBirth") else None

            if char_name and char_month and char_day:
                characters.append({
                    "type": "character",
                    "name": char_name,
                    # "image_url": char_image,
                    "series": series,
                    "favourites": char.get("favourites", 0),
                    "birth_month": char_month,
                    "birth_day": char_day,
                    "source": "anilist"
                })
    except Exception as e:
        print("⚠️ Character parse error:", e)
        import traceback
        traceback.print_exc()

    print(f"🎂 AniList characters: {len(characters)}")
    return characters


# ── STAFF (VOICE ACTORS) ────────────────────────────────
STAFF_QUERY = """
query {
  Page(page: 1, perPage: 10) {
    staff(isBirthday: true) {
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

    async with httpx.AsyncClient(timeout=30) as client:
        res = await client.post(
            ANILIST_URL,
            json={"query": STAFF_QUERY},
            headers=HEADERS_ANILIST
        )
        try:
            data = res.json()
        except:
            data = None

    staff_list = []

    try:
        if not data or not isinstance(data, dict):
            print("⚠️ AniList API returned invalid data")
            return staff_list
            
        # Handle API errors
        if "errors" in data:
            print("⚠️ AniList API error:", data.get("errors"))
            return staff_list
            
        page = (data.get("data") or {}).get("Page") or {}

        for person in page.get("staff", []):
            if not person or not isinstance(person, dict):
                continue
                
            # Filter by requested date (since API only supports isBirthday: true for today)
            person_month = person.get("dateOfBirth", {}).get("month") if person.get("dateOfBirth") else None
            person_day = person.get("dateOfBirth", {}).get("day") if person.get("dateOfBirth") else None
            
            if person_month != month or person_day != day:
                continue
                
            known_for = []
            grid_images = []

            characters = person.get("characters") or {}
            if characters and isinstance(characters, dict):
                for char in characters.get("nodes", [])[:6]:
                    if not char or not isinstance(char, dict):
                        continue
                    cname = char.get("name", {}).get("full", "") if char.get("name") else ""
                    cimg  = char.get("image", {}).get("large", "") if char.get("image") else ""

                    series = ""
                    media_nodes = char.get("media", {}).get("nodes", []) if char.get("media") else []
                    if media_nodes:
                        node = media_nodes[0]
                        if node and isinstance(node, dict):
                            title_dict = node.get("title") or {}
                            series = title_dict.get("english") or ""

                    if cname:
                        known_for.append(f"{cname} - {series}" if series else cname)

                    if cimg:
                        grid_images.append(cimg)

            person_name = person.get("name", {}).get("full", "") if person.get("name") else ""
            person_image = person.get("image", {}).get("large", "") if person.get("image") else ""
            
            staff_list.append({
                "type": "staff",
                "name": person_name,
                "image_url": person_image,
                "occupations": person.get("primaryOccupations", ["Voice Actor"]),
                "known_for": known_for,
                "grid_images": grid_images,
                "favourites": person.get("favourites", 0),
                "birth_month": person_month,
                "birth_day": person_day,
                "source": "anilist"
            })

    except Exception as e:
        print("⚠️ Staff parse error:", e)
        import traceback
        traceback.print_exc()

    print(f"🎂 Voice actors: {len(staff_list)}")
    return staff_list

# ── FINAL MERGE (FIXED) ────────────────────────────────
async def fetch_all_birthdays(month=None, day=None):
    now = datetime.now()
    month = month or now.month
    day = day or now.day

    # DISABLED: AniList API calls
    # anilist_chars = await fetch_character_birthdays(month, day)
    anilist_chars = []
    
    local_chars   = await load_local_birthdays(month, day)
    
    # DISABLED: AniList API calls
    # staff         = await fetch_staff_birthdays(month, day)
    staff = []

    combined = anilist_chars + local_chars + staff

    combined.sort(key=lambda x: x.get("favourites", 0), reverse=True)

    print(f"🎯 Total birthdays: {len(combined)}")

    return combined