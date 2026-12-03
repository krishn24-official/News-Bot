import asyncio
import os
import httpx

from app.config import (
    TELEGRAM_TOKEN,
    TELEGRAM_CHAT_ID,
    TELEGRAM_CHAT_ID_ANIME,
    TELEGRAM_CHAT_ID_HOLLYWOOD,
    TELEGRAM_CHAT_ID_INDIAN,
    TELEGRAM_CHAT_ID_DEV,
    TELEGRAM_CHAT_ID_INDIA_NEWS,
)

ACCOUNT_CHAT_IDS = {
    "anime": TELEGRAM_CHAT_ID_ANIME,
    "hollywood": TELEGRAM_CHAT_ID_HOLLYWOOD,
    "indian": TELEGRAM_CHAT_ID_INDIAN,
    "dev": TELEGRAM_CHAT_ID_DEV,
    # India news shares the Indian chat unless it gets its own
    "india_news": TELEGRAM_CHAT_ID_INDIA_NEWS or TELEGRAM_CHAT_ID_INDIAN,
}

async def send_telegram(message: str, chat_id: str = None, parse_mode: str = None):
    """Sends a message to Telegram. Tweet drafts stay plain text so a copy into X is exact."""
    
    target_chat_id = chat_id or TELEGRAM_CHAT_ID

    if not TELEGRAM_TOKEN or not target_chat_id:
        print("⚠️ Telegram credentials missing")
        return False

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
            payload = {
                "chat_id":                  target_chat_id,
                "text":                     message,
                "disable_web_page_preview": False
            }
            if parse_mode:
                payload["parse_mode"] = parse_mode
            response = await client.post(url, json=payload)

            if response.status_code == 200:
                print("📩 Telegram message sent")
                return True
            else:
                print("⚠️ Telegram error:", response.text)
                return False

    except httpx.ConnectTimeout:
        print("⚠️ Telegram connection timeout")
        return False
    except Exception as e:
        print("❌ Telegram error:", e)
        return False


async def send_telegram_message(message: str, chat_id: str = None):
    return await send_telegram(message, chat_id)


async def send_telegram_thread(tweets: list[str], header: str = "🔥 TRENDING DEEP DIVE", chat_id: str = None):
    """
    Sends a multi-tweet thread draft to Telegram as one header message
    followed by each tweet as its own message (so each is easy to
    individually copy-paste into X).
    """
    if not tweets:
        return False

    import html as _html
    await send_telegram(f"<b>{_html.escape(header)}</b>", chat_id, parse_mode="HTML")
    await asyncio.sleep(0.5)

    ok = True
    for tweet in tweets:
        sent = await send_telegram(tweet, chat_id)
        ok = ok and sent
        await asyncio.sleep(1)

    return ok


async def send_telegram_photo(photo_path: str, caption: str = "", chat_id: str = None):
    """
    Sends a photo file to Telegram with an optional caption.
    Used for birthday posters and other image posts.
    Returns True on success, False on failure.
    """

    target_chat_id = chat_id or TELEGRAM_CHAT_ID

    if not TELEGRAM_TOKEN or not target_chat_id:
        print("⚠️ Telegram credentials missing")
        return False

    if not os.path.exists(photo_path):
        print(f"⚠️ Photo not found: {photo_path}")
        return False

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"

            with open(photo_path, "rb") as photo_file:
                files   = {"photo": photo_file}
                data    = {
                    "chat_id":    target_chat_id,
                    "caption":    caption,
                    "parse_mode": "Markdown"
                }
                response = await client.post(url, data=data, files=files)

            if response.status_code == 200:
                print("🖼️ Telegram photo sent")
                return True
            else:
                print("⚠️ Telegram photo error:", response.text)
                return False

    except httpx.ConnectTimeout:
        print("⚠️ Telegram connection timeout")
        return False
    except Exception as e:
        print("❌ Telegram photo error:", e)
        return False