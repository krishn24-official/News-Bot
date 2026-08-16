"""
Entity Extraction
──────────────────
Pulls short, trend-trackable entities/topics out of an article
(character names, franchise crossovers, specific plot beats) so the
trend layer can count how many independent sources are talking about
the *same specific thing* — not just the same broad franchise.

Example:
  Title: "Doomsday trailer breakdown: Thor faces Doom in shocking scene"
  -> ["Thor vs Doctor Doom", "Avengers: Doomsday", "Doctor Doom"]
"""

import json
import re

from app.services.ai_service import _groq_chat
from app.services.text_utils import _normalize_key

ENTITY_SYSTEM_PROMPT = (
    "You extract trend-trackable entities from entertainment/tech news.\n"
    "Given a title and description, return ONLY a JSON array (no prose, no "
    "markdown fences) of 1-4 short strings — specific character names, "
    "franchise crossovers, matchups, or plot beats that fans would search "
    "or discuss. Prefer specific over generic: 'Thor vs Doctor Doom' is "
    "better than 'Marvel'. If nothing specific stands out, return []."
)


# _normalize_key moved to app.services.text_utils

async def extract_entities(title: str, description: str = "") -> list[dict]:
    """
    Returns a list of {"key": normalized_key, "display": original_text}.
    Falls back to [] on any parse failure — never raises.
    """
    user_prompt = f"Title: {title}\nDescription: {description[:300]}\n\nEntities JSON:"

    raw = await _groq_chat(ENTITY_SYSTEM_PROMPT, user_prompt, max_tokens=100)
    if not raw:
        return []

    # Strip accidental code fences
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        raw = raw.replace("json", "", 1).strip()

    try:
        items = json.loads(raw)
    except Exception:
        print("⚠️ Entity extraction: could not parse JSON:", raw[:120])
        return []

    if not isinstance(items, list):
        return []

    results = []
    seen_keys = set()
    for item in items:
        if not isinstance(item, str) or not item.strip():
            continue
        display = item.strip()
        key = _normalize_key(display)
        if not key or key in seen_keys:
            continue
        seen_keys.add(key)
        results.append({"key": key, "display": display})

    return results[:4]
