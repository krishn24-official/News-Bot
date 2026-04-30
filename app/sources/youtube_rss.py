import feedparser
import httpx
import time
import re

from app.services.date_utils import normalize_datetime, parse_published_entry


CHANNELS = {

    # 🎮 Gaming Media
    "IGN": "UCKy1dAqELo0zrOtPkf0eTMw",
    "GameSpot": "UCbu2SsF-Or3Rsn3NxqODImw",
    "PlayStation": "UC-2Y8dQb0S6DtpxNgAKoJKA",
    "Xbox": "UCjBp_7RuDBUYbd1LegWEJ8g",
    "Nintendo": "UCg0m_Ah8P_MQbnn77-vYnYw",
    "Eurogamer": "UCciKycgzURdymx-GRSY2_dA",
    "PC Gamer": "UCgaPRP68bbyHnfkPhWWBrNw",

    # 🎮 Game Publishers
    "Bandai Namco": "UC_ntXHv-XdKCD7CPynVvkEw",
    "Ubisoft": "UCBMvc6jvuTxH6TNo9ThpYjg",
    "Square Enix": "UC1rFmaGLYr0Ve_Y_soxZNWQ",
    "Capcom": "UCyu6s6xOZLp3oF3v2sY1pMA",
    "Epic Games": "UC5Qk8mWBwtMyEj7iQQYRk1A",
    "SEGA": "UCvP1E4d3oVYgF7UQ4Y7w9Qg",

    # 📚 Manga / Anime Publishers
    "Shonen Jump": "UCq6RwdK2z9J1c4e0r6LrJ9Q",
    "Kodansha": "UCc4H9K7U1Y8eX9j2d7l5w8g",
    "VIZ Media": "UCVvjszLZJ2vKxN3s0f1g7UQ",
    "Aniplex USA": "UC14Fh2jFz5dC2b4VZ9K3gHg",
    "Toei Animation": "UC6G0dK1qV3sG8kF8n3p2bFg",
    "Funimation": "UCsoVJBHODdESD_CZobHW5Yw",
    "Sentai Filmworks": "UC2FwiPk6BYIpnBzN20lEhYA",
    "Adult Swim Anime": "UCEfC5AEyIrblYt3oj_WSIxg",

    # 🎥 Anime Streaming
    "Crunchyroll": "UCJ2iMLyk8wOON6E4Wg8G6hQ",
    "Netflix Anime": "UC6nSFpj9HTCZ5t-N3Rm3-HA",
    "Muse Asia": "UCSHc1lq9z7z6R3hF9f6z2hQ",
    "Ani-One Asia": "UC0wNSTMWIL3qaorLx0jie6A",

    # 📺 Streaming Platforms
    "Netflix": "UCWOA1ZGywLbqmigxE4Qlvuw",
    "Prime Video": "UCQJWtTnAHhEG5w4uN0udnUQ",
    "Disney+": "UCQH8A5nWnqz9b8p8f8z2b4A",
    "Apple TV+": "UCx-KWLTKlB83hDI6UKECtJQ",
    "HBO": "UCx-KWLTKlB83hDI6UKECtJQ",

    # 🎬 Movie Studios
    "Marvel": "UCvC4D8onUfXzvjTOM-dBfEA",
    "DC": "UCb5dKvci-z2VYkfZOIXx6qQ",
    "Warner Bros": "UCjmJDM5pRKbUlVIzDYYWb6g",
    "Sony Pictures": "UCz97F7dMxBNOfGYu3rx8aCw",
    "Universal Pictures": "UCq0OueAsdxH6b8nyAspwViw",
    "Paramount Pictures": "UCVEuKjH1Y1uJ7o1nV1q9pFw",
    "Lionsgate": "UCJ6nMHaJPZvsJ-HmUmj1SeA",
    "20th Century Studios": "UC2-BeLxzUBSs0uSrmzWhJuQ",
    "A24": "UCuPivVjnfNo4mb3Oog_frZg",

    # 🎬 Trailer Channels
    "Rotten Tomatoes Trailers": "UCi8e0iOVk1fEOogdfu4YgfA",
    "JoBlo Movie Trailers": "UCwBVegPrhU9oC8kV6y0l7pQ",
    "FilmSelect Trailer": "UCk5qv4hC3V9d8m1V9VY6r7Q",
    "Movie Coverage": "UCnKZgXf6b2t7y9bKX4gVY2Q",
    "Screen Junkies": "UCOpcACMWblDls9Z6GERVi1A",
    "Movieclips Trailers": "UCnCpbc39mWAhYkg1PP3pnug",
    "Fandango Movieclips": "UCXzo_mCLOMI0LpUBdXxapVw",

    # 🇮🇳 Indian Studios
    "T-Series": "UCq-Fj5jknLsUf-MWSy4_brA",
    "Yash Raj Films": "UCbTLwN10NoCU4WDzLf1JMOA",
    "Sun Pictures": "UC6KQz8s5yGxk8f1Y9b7gA2Q",
    "Hombale Films": "UCLJQd7Jk1F1y8z8q9c5n9Xg",
    "Dharma Productions": "UCzY0qXQv2PZ7g9p4o2uR7BQ",
    "Mythri Movie Makers": "UCqvC1l7P4o0sN2r2n2cFQ7A",

    # 🇮🇳 OTT India
    "Netflix India": "UCZSNzBgFub_WWil6TOTYwAg",
    "Prime Video India": "UC4zWG9LccdWGUlF77LZ8toA",
    "Jio Studios": "UC8nFv5Cq9c7k2o9v9J8k9xQ"
}

KEYWORDS = [
    "trailer",
    "official trailer",
    "teaser",
    "announcement",
    "first look"
]


def extract_description(entry) -> str:
    """
    Extracts and cleans description from a YouTube RSS entry.
    Looks for cast, director, music, release date info.
    Returns empty string if nothing useful found.
    """
    description = ""

    # Try different fields feedparser may populate
    if hasattr(entry, "summary"):
        description = entry.summary
    elif hasattr(entry, "description"):
        description = entry.description
    elif hasattr(entry, "content") and entry.content:
        description = entry.content[0].get("value", "")

    # Strip HTML tags
    description = re.sub(r"<[^>]+>", "", description).strip()

    # Limit to first 500 chars to keep it relevant
    return description[:500] if description else ""


# -----------------------------
# 📺 RSS YouTube (accurate)
# -----------------------------
async def fetch_youtube_news():

    articles = []

    current_time = time.time()
    last_24_hours = 24 * 60 * 60

    for name, channel_id in CHANNELS.items():

        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"

        try:

            feed = feedparser.parse(url)

            for entry in feed.entries:

                published_at = parse_published_entry(entry)
                if not published_at:
                    continue

                if (time.time() - published_at.timestamp()) <= last_24_hours:
                    title = entry.title.lower()
                    if any(k in title for k in KEYWORDS):
                        video_id = entry.yt_videoid
                        description = extract_description(entry)

                        articles.append({
                            "title": entry.title,
                            "url": f"https://youtube.com/watch?v={video_id}",
                            "source": "youtube",
                            "youtube_id": video_id,
                            "description": description,
                            "published_at": published_at
                        })

        except Exception as e:
            print("YouTube RSS error:", e)

    print("📺 YouTube RSS:", len(articles))

    return articles


# -----------------------------
# ⚡ FAST YouTube detection
# -----------------------------
async def fetch_fast_youtube():

    articles = []

    async with httpx.AsyncClient(timeout=20) as client:

        for name, channel_id in CHANNELS.items():

            url = f"https://www.youtube.com/channel/{channel_id}/videos"

            try:

                response = await client.get(url)
                html = response.text

                videos = re.findall(r"watch\?v=(.{11})", html)
                unique_videos = list(dict.fromkeys(videos))[:5]

                for video_id in unique_videos:

                    articles.append({
                        "title": f"New video detected from {name}",
                        "url": f"https://youtube.com/watch?v={video_id}",
                        "source": "youtube_fast",
                        "youtube_id": video_id,
                        "description": "",   # no description available here
                        "published_at": normalize_datetime(time.time())
                    })

            except Exception as e:
                print("Fast YouTube error:", e)

    print("⚡ Fast YouTube:", len(articles))

    return articles