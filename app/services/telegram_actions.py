"""
Telegram delivery (optional)
────────────────────────────
Off unless TELEGRAM_ENABLED=true. The web dashboard is the main way to see
drafts; Telegram is an extra copy for people who want it on their phone.

Each draft arrives in the account's Telegram chat with buttons:

  [✍️ Open in X]                         free: X opens with the post typed in
  [✅ Post to @handle]  [❌ Skip]         only for accounts with X API tokens
  [🔗 Source]

Only Telegram users listed in TELEGRAM_ADMIN_IDS can tap Post or Skip. Anyone
else gets an alert with their own id, so the owner can find their id by
tapping once.

Updates are read with long polling (getUpdates). Run one app instance per bot
token, or Telegram rejects the second poller with a 409 conflict.
"""

import asyncio
import os

import httpx

from app.config import TELEGRAM_TOKEN
from app.services import x_poster, draft_store

TELEGRAM_ENABLED = os.getenv("TELEGRAM_ENABLED", "false").strip().lower() == "true"

ADMIN_IDS = {
    part.strip() for part in (os.getenv("TELEGRAM_ADMIN_IDS") or "").split(",") if part.strip()
}


async def _tg(method: str, payload: dict, timeout: float = 60) -> dict | None:
    if not TELEGRAM_TOKEN:
        return None
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/{method}", json=payload
            )
        data = response.json()
        if not data.get("ok"):
            print(f"⚠️ Telegram {method} error:", data.get("description"))
            return None
        return data
    except Exception as e:
        print(f"⚠️ Telegram {method} failed:", repr(e))
        return None


# ── Sending drafts ───────────────────────────────────────────────────────────

def intent_url(text: str) -> str:
    """X's free share link: opens the composer (app or web) with the text filled in."""
    from urllib.parse import quote
    return "https://x.com/intent/post?text=" + quote(text, safe="")


def _keyboard(draft_id: str, account: str, source_url: str) -> dict:
    row = [
        {"text": f"✅ Post to @{x_poster.account_handle(account)}", "callback_data": f"post:{draft_id}"},
        {"text": "❌ Skip", "callback_data": f"skip:{draft_id}"},
    ]
    rows = [row]
    if source_url.startswith("http"):
        rows.append([{"text": "🔗 Source", "url": source_url}])
    return {"inline_keyboard": rows}


def _done_keyboard(label: str, url: str = "") -> dict:
    button = {"text": label, "url": url} if url else {"text": label, "callback_data": "noop"}
    return {"inline_keyboard": [[button]]}


async def send_draft(account: str, chat_id: str, tweets: list[str], source_url: str = "",
                     header: str = "", draft_id: str = "") -> bool:
    """
    Sends the post exactly as it will appear on X. Threads arrive as one
    message per post, and the buttons sit on the last one. Post/Skip buttons
    need the draft_id of a stored draft.
    """
    if not chat_id:
        print(f"⚠️ No Telegram chat for '{account}'")
        return False

    x_ready = x_poster.prepare_for_x(tweets)
    if not x_ready:
        return False

    if header:
        await _tg("sendMessage", {"chat_id": chat_id, "text": header})

    last_rows: list = []
    if draft_id and x_poster.account_mode(account) in {"approve", "auto"}:
        last_rows = _keyboard(draft_id, account, source_url)["inline_keyboard"]
    elif source_url.startswith("http"):
        last_rows = [[{"text": "🔗 Source", "url": source_url}]]

    ok = True
    for index, text in enumerate(x_ready):
        payload = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
        rows: list = []
        # Free path: X opens with this post typed in, then you tap Post.
        # Later parts of a thread are posted as replies, so only the first gets the button.
        if index == 0:
            label = "✍️ Open in X" if len(x_ready) == 1 else f"✍️ Open 1/{len(x_ready)} in X"
            rows.append([{"text": label, "url": intent_url(text)}])
        if index == len(x_ready) - 1:
            rows.extend(last_rows)
        if rows:
            payload["reply_markup"] = {"inline_keyboard": rows}
        ok = ok and (await _tg("sendMessage", payload)) is not None
        if len(x_ready) > 1:
            await asyncio.sleep(0.5)
    return ok


async def send_posted_notice(chat_id: str, tweets: list[str], post_url: str, header: str = "") -> bool:
    """Auto mode: show what went out, with a link to it."""
    text = "\n\n".join(tweets)
    if header:
        text = f"{header}\n\n{text}"
    payload = {
        "chat_id": chat_id,
        "text": f"🤖 Auto-posted\n\n{text}"[:4000],
        "disable_web_page_preview": True,
        "reply_markup": _done_keyboard("🐦 View on X", post_url),
    }
    return (await _tg("sendMessage", payload)) is not None


# ── Button handling ──────────────────────────────────────────────────────────

async def _answer(callback_id: str, text: str, alert: bool = False) -> None:
    await _tg("answerCallbackQuery", {
        "callback_query_id": callback_id, "text": text[:200], "show_alert": alert,
    })


async def _set_buttons(message: dict, markup: dict) -> None:
    await _tg("editMessageReplyMarkup", {
        "chat_id": message["chat"]["id"],
        "message_id": message["message_id"],
        "reply_markup": markup,
    })


async def handle_callback(query: dict) -> None:
    callback_id = query["id"]
    data = query.get("data") or ""
    message = query.get("message") or {}
    user_id = str((query.get("from") or {}).get("id", ""))

    if data == "noop" or ":" not in data:
        await _answer(callback_id, "")
        return

    if user_id not in ADMIN_IDS:
        await _answer(
            callback_id,
            f"Not allowed. Your Telegram id is {user_id}. Add it to TELEGRAM_ADMIN_IDS in .env.",
            alert=True,
        )
        return

    action, draft_id = data.split(":", 1)

    if action == "skip":
        await draft_store.update_draft(draft_id, status="skipped")
        await _answer(callback_id, "Skipped")
        if message:
            await _set_buttons(message, _done_keyboard("❌ Skipped"))
        return

    if action != "post":
        await _answer(callback_id, "")
        return

    if (await draft_store.get_draft(draft_id) or {}).get("status") != "pending":
        await _answer(callback_id, "This draft was already handled or has expired.", alert=True)
        return

    await _answer(callback_id, "Posting…")
    result = await draft_store.publish_draft(draft_id)

    if result["ok"]:
        if message:
            await _set_buttons(message, _done_keyboard("🐦 Posted, view on X", result["url"]))
        if result["error"] and message:
            await _tg("sendMessage", {"chat_id": message["chat"]["id"], "text": f"⚠️ {result['error']}"})
    elif message:
        await _tg("sendMessage", {
            "chat_id": message["chat"]["id"],
            "reply_to_message_id": message["message_id"],
            "text": f"❌ Not posted: {result['error']}",
        })


async def poll_telegram_buttons() -> None:
    """Long-polls Telegram for button taps for as long as the app runs."""
    if not TELEGRAM_ENABLED or not TELEGRAM_TOKEN:
        return
    if not ADMIN_IDS:
        print("⚠️ TELEGRAM_ADMIN_IDS is empty: Post buttons will only reply with the tapper's id")

    # A webhook blocks getUpdates. This app does not use one, so clear any left over.
    await _tg("deleteWebhook", {"drop_pending_updates": False})
    print("👂 Listening for Telegram button taps")

    offset = None
    failures = 0
    while True:
        payload = {"timeout": 30, "allowed_updates": ["callback_query"]}
        if offset is not None:
            payload["offset"] = offset
        data = await _tg("getUpdates", payload, timeout=40)
        if data is None:
            failures += 1
            await asyncio.sleep(min(60, 5 * failures))
            continue
        failures = 0
        for update in data.get("result", []):
            offset = update["update_id"] + 1
            query = update.get("callback_query")
            if query:
                try:
                    await handle_callback(query)
                except Exception as e:
                    print("❌ Button handling error:", repr(e))
