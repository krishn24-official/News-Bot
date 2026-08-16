import re

LISTICLE_PATTERN = re.compile(
    r"\b(top|best|worst|all)\s+\d+\b|\b\d+\s+(best|worst|greatest|things|movies|shows|characters|villains|moments|reasons|ways)\b|,\s*ranked\b",
    re.IGNORECASE,
)

def is_listicle(title: str) -> bool:
    """Cheap regex-based check — no LLM call needed. Catches patterns
    like 'Top 10 X', 'All 16 X, Ranked', '25 Best X'."""
    return bool(LISTICLE_PATTERN.search(title))
