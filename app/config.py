import os
from dotenv import load_dotenv

load_dotenv()

# ── AI ────────────────────────────────────────────────
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# ── Database ──────────────────────────────────────────
MONGO_URI = os.getenv("MONGO_URI")

# ── TMDB (ADD THIS) ───────────────────────────────────
TMDB_API_KEY = os.getenv("TMDB_API_KEY")

# ── X (Twitter) ───────────────────────────────────────
TWITTER_API_KEY       = os.getenv("TWITTER_API_KEY")
TWITTER_API_SECRET    = os.getenv("TWITTER_API_SECRET")
TWITTER_ACCESS_TOKEN  = os.getenv("TWITTER_ACCESS_TOKEN")
TWITTER_ACCESS_SECRET = os.getenv("TWITTER_ACCESS_SECRET")

# ── Telegram ──────────────────────────────────────────
TELEGRAM_TOKEN   = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
TELEGRAM_CHAT_ID_ANIME = os.getenv("TELEGRAM_CHAT_ID_ANIME")
TELEGRAM_CHAT_ID_HOLLYWOOD = os.getenv("TELEGRAM_CHAT_ID_HOLLYWOOD")
TELEGRAM_CHAT_ID_INDIAN = os.getenv("TELEGRAM_CHAT_ID_INDIAN")
TELEGRAM_CHAT_ID_DEV = os.getenv("TELEGRAM_CHAT_ID_DEV")
TELEGRAM_CHAT_ID_INDIA_NEWS = os.getenv("TELEGRAM_CHAT_ID_INDIA_NEWS")