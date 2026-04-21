import os
import httpx

TELEGRAM_TOKEN   = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")


async def send_telegram(message: str):
    """Sends a plain text message to Telegram."""

    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("⚠️ Telegram credentials missing")
        return False

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
            payload = {
                "chat_id":                  TELEGRAM_CHAT_ID,
                "text":                     message,
                "parse_mode":               "HTML",
                "disable_web_page_preview": False
            }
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


async def send_telegram_message(message: str):
    return await send_telegram(message)


async def send_telegram_photo(photo_path: str, caption: str = ""):
    """
    Sends a photo file to Telegram with an optional caption.
    Used for birthday posters and other image posts.
    Returns True on success, False on failure.
    """

    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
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
                    "chat_id":    TELEGRAM_CHAT_ID,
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