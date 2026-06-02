import asyncio
import httpx
import re
import sys

if sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

import re

from app.db import db

ANILIST_URL = "https://graphql.anilist.co"

query = """
query ($anime: String, $page: Int) {
  Media(search: $anime, type: ANIME) {
    title {
      english
      romaji
    }
    characters(sort: ROLE, page: $page, perPage: 25) {
      pageInfo {
        hasNextPage
        currentPage
      }
      edges {
        role
        node {
          id
          name {
            full
            native
          }
          image {
            large
          }
          gender
          description
          age
          dateOfBirth {
            day
            month
          }
        }
      }
    }
  }
}
"""

def create_slug(title):
    if not title:
        return "unknown"
    return re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')

def transform_character(character, anime_db_id, role):
    date_of_birth = character.get("dateOfBirth") or {}
    name_obj = character.get("name") or {}
    full_name = name_obj.get("full") or name_obj.get("native") or "Unknown"
    
    image_obj = character.get("image") or {}
    image_url = image_obj.get("large")
    
    return {
        "_id": str(character.get("id")),
        "name": full_name,
        "image": image_url,
        "gender": character.get("gender"),
        "description": character.get("description"),
        "age": character.get("age"),
        "birth_day": date_of_birth.get("day"),
        "birth_month": date_of_birth.get("month"),
        "role": role,
        "anime_ids": [anime_db_id]
    }

async def fetch_and_save(anime_name):
    character_collection = db["characters"]
    page = 1
    total_saved = 0

    async with httpx.AsyncClient(timeout=30) as client:
        while True:
            print(f"\n📄 Fetching page {page} for {anime_name}...")
            variables = {
                "anime": anime_name,
                "page": page
            }
            
            try:
                response = await client.post(
                    ANILIST_URL,
                    json={
                        "query": query,
                        "variables": variables
                    }
                )
                response.raise_for_status()
                data = response.json()
            except Exception as e:
                print(f"❌ Error fetching from Anilist: {e}")
                break

            # ERROR HANDLING
            if "errors" in data:
                print("❌ GraphQL Errors:")
                print(data["errors"])
                break

            media = data.get("data", {}).get("Media")

            if not media:
                print("❌ No media found")
                break

            title = (
                media["title"].get("english")
                or media["title"].get("romaji")
            )

            anime_slug = create_slug(title)
            anime_db_id = f"anime_{anime_slug}"

            characters_data = media.get("characters", {})
            characters = characters_data.get("edges", [])
            
            if not characters:
                print("❌ No characters found in media")
                break

            for character_edge in characters:
                role = character_edge.get("role")
                character = character_edge.get("node")

                if not character:
                    continue

                if not character.get("name", {}).get("full"):
                    continue

                formatted_character = transform_character(
                    character,
                    anime_db_id,
                    role
                )

                # CHECK EXISTING CHARACTER
                existing_character = await character_collection.find_one(
                    {"_id": formatted_character["_id"]}
                )

                if existing_character:
                    # MERGE ANIME IDS
                    existing_anime_ids = existing_character.get(
                        "anime_ids",
                        []
                    )
                    merged_anime_ids = list(
                        set(
                            existing_anime_ids +
                            formatted_character["anime_ids"]
                        )
                    )
                    formatted_character["anime_ids"] = merged_anime_ids

                await character_collection.replace_one(
                    {"_id": formatted_character["_id"]},
                    formatted_character,
                    upsert=True
                )

                total_saved += 1
                print(f"✅ Saved: {formatted_character['name']}")

            page_info = characters_data.get("pageInfo", {})
            has_next_page = page_info.get("hasNextPage")

            if not has_next_page:
                break

            page += 1

    print(f"\n🎉 Total characters saved for {anime_name}: {total_saved}")

async def main():
    print("🚀 Starting character ingestion...")
    # await fetch_and_save("Naruto")
    # await fetch_and_save("Naruto: Shippuden")
    # await fetch_and_save("Boruto: Naruto Next Generations")
    # await fetch_and_save("BORUTO: NARUTO THE MOVIE")
    # await fetch_and_save("ONE PIECE")
    # await fetch_and_save("Jujutsu Kaisen: Kaigyoku・Gyokusetsu")
    # await fetch_and_save("Jujutsu Kaisen 2nd Season")
    # await fetch_and_save("Jujutsu Kaisen: Shimetsu Kaiyuu - Zenpen")
    # await fetch_and_save("Jujutsu Kaisen 0")
    # await fetch_and_save("Jujutsu Kaisen")
    # await fetch_and_save("Kimetsu no Yaiba")
    # await fetch_and_save("Kimetsu no Yaiba: Yuukaku-hen")
    # await fetch_and_save("Kimetsu no Yaiba: Mugen Ressha-hen")
    # await fetch_and_save("Kimetsu no Yaiba: Hashira Geiko-hen")
    # await fetch_and_save("Kimetsu no Yaiba: Katanakaji no Sato-hen")
    # await fetch_and_save("Kimetsu no Yaiba: Mugenjou-hen Movie 1 - Akaza Sairai")
    # await fetch_and_save("Ore dake Level Up na Ken")
    # await fetch_and_save("Ore dake Level Up na Ken: ReAwakening")
    # await fetch_and_save("Ore dake Level Up na Ken: Season 2 - Arise from the Shadow")
    # await fetch_and_save("Chainsaw Man")
    # await fetch_and_save("Chainsaw Man: Reze-hen")
    # await fetch_and_save("One Punch Man")
    # await fetch_and_save("One Punch Man 2")
    # await fetch_and_save("One Punch Man 3")
    # await fetch_and_save("Sousou no Frieren")
    # await fetch_and_save("Sousou no Frieren 2nd Season")
    await fetch_and_save("Dragon Ball")
    await fetch_and_save("Dragon Ball Z")
    await fetch_and_save("Dragon Ball Super")
    await fetch_and_save("Dragon Ball GT")
    await fetch_and_save("dragon Ball Kai")
    await fetch_and_save("Dragon Ball DAIMA ")
    await fetch_and_save("DEATH NOTE")
    await fetch_and_save("Dr. STONE")
    await fetch_and_save("Dr. STONE: STONE WARS")
    await fetch_and_save("Dr. STONE: Ryuusui")
    await fetch_and_save("Dr. STONE: SCIENCE FUTURE")
    await fetch_and_save("Dr. STONE: NEW WORLD")
    await fetch_and_save("Dr. STONE: NEW WORLD Part 2")
    await fetch_and_save("Dr. STONE: SCIENCE FUTURE Part 3")
    await fetch_and_save("Dr. STONE: SCIENCE FUTURE Part 2")
    await fetch_and_save("LIAR GAME")
    await fetch_and_save("Shigatsu wa Kimi no Uso")
    await fetch_and_save("Kimi no Na wa.")
    await fetch_and_save("Tenki no Ko")
    

if __name__ == "__main__":
    asyncio.run(main())
