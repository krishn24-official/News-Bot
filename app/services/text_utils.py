import re

def _normalize_key(text: str) -> str:
    """Lowercase, strip punctuation/extra whitespace -> stable dedup key."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text
