from dotenv import load_dotenv
load_dotenv()
import asyncio
import httpx
from app.sources.youtube_rss import CHANNELS
from app.services.ai_service import _groq_chat
from app.db import collection, client

async def test_groq():
    print("Testing Groq API...")
    try:
        response = await _groq_chat("You are a helpful assistant.", "Say 'OK' if you can hear me.")
        if response:
            print(f"[OK] Groq API is working. Response: {response}")
        else:
            print("[ERROR] Groq API failed to return a valid response.")
    except Exception as e:
        print(f"[ERROR] Groq API Error: {e}")

async def test_mongodb():
    print("Testing MongoDB...")
    try:
        await client.admin.command('ping')
        print("[OK] MongoDB is working.")
    except Exception as e:
        print(f"[ERROR] MongoDB Error: {e}")

async def test_youtube_channels():
    print(f"Testing {len(CHANNELS)} YouTube Channels...")
    failed_channels = []
    async with httpx.AsyncClient(timeout=15) as client:
        for name, channel_id in CHANNELS.items():
            url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
            try:
                response = await client.get(url)
                if response.status_code == 200:
                    if "<feed " in response.text or "<rss " in response.text:
                        print(f"[OK] {name} ({channel_id}) - OK")
                    else:
                        print(f"[WARN] {name} ({channel_id}) - Not a valid RSS feed")
                        failed_channels.append(name)
                elif response.status_code == 404:
                    print(f"[ERROR] {name} ({channel_id}) - HTTP 404 (Channel ID might be wrong or missing RSS)")
                    failed_channels.append(name)
                else:
                    print(f"[ERROR] {name} ({channel_id}) - HTTP {response.status_code}")
                    failed_channels.append(name)
            except Exception as e:
                print(f"[ERROR] {name} ({channel_id}) - Error: {e}")
                failed_channels.append(name)
    
    if failed_channels:
        print(f"\n[WARN] The following channels had issues: {', '.join(failed_channels)}")
    else:
        print("\n[OK] All YouTube channel IDs are working!")

async def main():
    await test_groq()
    print("-" * 30)
    await test_mongodb()
    print("-" * 30)
    await test_youtube_channels()

if __name__ == "__main__":
    asyncio.run(main())
