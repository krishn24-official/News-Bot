import asyncio
import httpx

async def test_anilist():
    query = """
    query ($id: Int) {
      Character(id: $id) {
        image { large }
      }
    }
    """

    # Test with Goku's AniList ID (246)
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(
            "https://graphql.anilist.co",
            json={"query": query, "variables": {"id": 246}},
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "Mozilla/5.0",
            }
        )
        print(f"Status: {r.status_code}")
        if r.status_code == 200:
            data = r.json()
            print(f"Data: {data}")
        else:
            print(f"Error: {r.text}")

if __name__ == "__main__":
    asyncio.run(test_anilist())