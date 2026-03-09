import httpx
import re
import time

CHANNELS = {
    "Prime Video": "https://www.youtube.com/@PrimeVideo/videos",
    "Marvel": "https://www.youtube.com/@marvel/videos",
    "Netflix": "https://www.youtube.com/@Netflix/videos",
    "Warner Bros": "https://www.youtube.com/@WarnerBros/videos",
    "Sony Pictures": "https://www.youtube.com/@SonyPictures/videos",
    "Universal": "https://www.youtube.com/@UniversalPictures/videos",
    "Crunchyroll": "https://www.youtube.com/@Crunchyroll/videos"
}

KEYWORDS = [
    "trailer",
    "teaser",
    "official trailer",
    "announcement",
    "first look"
]


async def fetch_fast_youtube():

    articles = []

    async with httpx.AsyncClient(timeout=20) as client:

        for name, url in CHANNELS.items():

            try:

                response = await client.get(url)
                html = response.text

                videos = re.findall(r"watch\?v=(.{11})", html)

                videos = list(dict.fromkeys(videos))[:5]

                for video_id in videos:

                    video_url = f"https://youtube.com/watch?v={video_id}"

                    articles.append({
                        "title": f"New video detected from {name}",
                        "url": video_url,
                        "source": "youtube",
                        "youtube_id": video_id,
                        "created_utc": time.time()
                    })

            except Exception as e:
                print("YouTube fast error:", e)

    print("⚡ Fast YouTube detections:", len(articles))

    return articles