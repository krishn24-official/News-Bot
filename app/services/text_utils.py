import re

def _normalize_key(text: str) -> str:
    """Lowercase, strip punctuation/extra whitespace -> stable dedup key."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text


_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "into", "over", "after", "about",
    "new", "its", "his", "her", "their", "are", "was", "has", "have", "will", "just",
    "first", "official", "officially", "reveals", "revealed", "announces", "announced",
    "season", "episode", "trailer", "teaser", "update", "report", "reports", "says",
    "box", "office", "day", "week", "weekend", "collection", "crore", "worldwide", "film", "movie",
}


def content_words(text: str) -> set[str]:
    """Words that say what a story is about, for near-duplicate checks."""
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def is_same_story(a: str, b: str) -> bool:
    """
    True when two headlines tell the same story: at least three topic words
    in common, and most of the words shared.
    """
    wa, wb = content_words(a), content_words(b)
    shared = len(wa & wb)
    return shared >= 3 and shared / len(wa | wb) >= 0.5
