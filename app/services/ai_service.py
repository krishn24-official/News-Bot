import asyncio
import httpx
import json
import os
import re

from app.services.text_utils import _normalize_key

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY is not set in environment variables")


async def _groq_chat(system_prompt: str, user_prompt: str, max_tokens: int = 200) -> str:
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    data = {
        "model": "qwen/qwen3.8-27b",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_prompt},
        ],
        "temperature": 0.6,
        "max_tokens": max_tokens,
    }

    max_retries = 3
    for attempt in range(max_retries):
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(url, headers=headers, json=data)
                response.raise_for_status()
                result = response.json()
                content = result["choices"][0]["message"].get("content") or ""
                content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()
                return content

        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429 and attempt < max_retries - 1:
                print(f"⚠️ GROQ Rate Limit reached. Retrying in 5 seconds... (Attempt {attempt + 1}/{max_retries})")
                await asyncio.sleep(5)
                continue
            print("❌ GROQ HTTP ERROR:", e.response.text)
            return ""
        except Exception as e:
            print("❌ GROQ UNKNOWN ERROR:", str(e))
            return ""


async def classify_and_extract(title: str, description: str = "") -> dict:
    """
    Single Groq call that returns BOTH the category and trend-trackable
    entities for an article. Replaces separate categorize_news() +
    extract_entities() calls to cut request volume.
    Returns: {"category": str, "entities": [{"key": str, "display": str}, ...]}
    """
    system_prompt = (
        "You are an entertainment/tech news classifier and entity extractor.\n"
        "Read the provided title and description, and return ONLY a JSON object (no prose, no markdown fences) with this shape:\n"
        '{"category": "<one of: Movies, TV Shows, Anime, Manga, Games, Tech, Other>",\n'
        ' "entities": ["<1-4 short specific entity/topic strings>"]}\n'
        "Category rules: Categorize it into EXACTLY ONE of the categories. "
        "If it is a video game, output 'Games'. If it is an anime series or movie, output 'Anime'. "
        "If it is a live-action film, output 'Movies'. If it is a live-action series, output 'TV Shows'. "
        "If it is a manga comic, output 'Manga'. If it is programming/software/tech industry news, output 'Tech'.\n"
        "Entity rules: Extract 1-4 short strings — specific character names, "
        "franchise crossovers, matchups, or plot beats that fans would search "
        "or discuss. Prefer specific over generic: 'Thor vs Doctor Doom' is "
        "better than 'Marvel'. If nothing specific stands out, return an empty array []."
    )
    
    user_prompt = f"Title: {title}\nDescription: {description[:300]}\n\nJSON Output:"
    
    raw = await _groq_chat(system_prompt, user_prompt, max_tokens=150)
    
    default_result = {"category": "Other", "entities": []}
    
    if not raw:
        return default_result

    # Strip accidental code fences
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        raw = raw.replace("json", "", 1).strip()
        
    try:
        data = json.loads(raw)
    except Exception:
        print("⚠️ classify_and_extract: could not parse JSON:", raw[:120])
        return default_result
        
    category_raw = data.get("category", "")
    entities_raw = data.get("entities", [])
    
    valid_categories = ["Movies", "TV Shows", "Anime", "Manga", "Games", "Tech", "Other"]
    category_clean = category_raw.strip().strip('.').strip('"').strip("'")
    
    category = "Other"
    for valid in valid_categories:
        if valid.lower() in category_clean.lower():
            category = valid
            break
            
    if not isinstance(entities_raw, list):
        entities_raw = []
        
    results = []
    seen_keys = set()
    for item in entities_raw:
        if not isinstance(item, str) or not item.strip():
            continue
        display = item.strip()
        key = _normalize_key(display)
        if not key or key in seen_keys:
            continue
        seen_keys.add(key)
        results.append({"key": key, "display": display})
        
    return {"category": category, "entities": results[:4]}


# DEPRECATED: use classify_and_extract instead
async def categorize_news(title: str, description: str = "") -> str:
    """
    Categorizes the news into one of the specific fields.
    Categories: Movies, TV Shows, Anime, Manga, Games, Tech, Other
    """
    system_prompt = (
        "You are an entertainment news classifier. "
        "Read the provided title and description, and classify it into EXACTLY ONE of the following categories: "
        "Categories: Movies, TV Shows, Anime, Manga, Games, Tech, Other. "
        "Return ONLY the exact category name as a single string, with no additional text or punctuation. "
        "If it is a video game, output 'Games'. If it is an anime series or movie, output 'Anime'. "
        "If it is a live-action film, output 'Movies'. If it is a live-action series, output 'TV Shows'. "
        "If it is a manga comic, output 'Manga'. If it is programming/software/tech industry news, output 'Tech'."
    )
    
    user_prompt = f"Title: {title}\nDescription: {description[:300]}\n\nCategory:"
    
    category = await _groq_chat(system_prompt, user_prompt, max_tokens=10)
    
    # Clean up response
    valid_categories = ["Movies", "TV Shows", "Anime", "Manga", "Games", "Tech", "Other"]
    
    category_clean = category.strip().strip('.').strip('"').strip("'")
    
    for valid in valid_categories:
        if valid.lower() in category_clean.lower():
            return valid
            
    return "Other"


# X wraps every link as t.co and counts it as 23 characters, not the raw URL length.
X_URL_WEIGHT = 23
X_LIMIT = 280


def _clean_tweet_body(body: str) -> str:
    text = (body or "").strip().strip("`")
    if text.lower().startswith("tweet:"):
        text = text.split(":", 1)[1].strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {'"', "'"}:
        text = text[1:-1].strip()
    lines = [line.strip() for line in text.splitlines()]
    compact = []
    blank = False
    for line in lines:
        if not line:
            if compact and not blank:
                compact.append("")
            blank = True
            continue
        compact.append(line)
        blank = False
    return "\n".join(compact).strip()


def _shape_for_x(body: str) -> str:
    """Put the hook on its own line when the model returns one paragraph."""
    if "\n" in body:
        return body
    match = re.match(r"^(.+?[.!?])\s+(\S.{20,})$", body, re.S)
    if not match:
        return body
    return f"{match.group(1)}\n\n{match.group(2)}"


def _trim_to_sentence(body: str, limit: int) -> str:
    if len(body) <= limit:
        return body
    window = body[:limit]
    for punct in [".", "!", "?"]:
        last = window.rfind(punct)
        if last > limit // 2:
            return window[: last + 1].strip()
    cut = window.rsplit(" ", 1)[0].rstrip(",;: ")
    return cut.strip()


async def generate_tweet(title: str, url: str, hashtags: str,
                         description: str = "", full_content: str = "",
                         category: str = "") -> str:
    """
    Drafts one X post that can be copied straight out of Telegram.

    Shape:
      Specific hook

      One concrete fact

      #OneSpecificTag
      source_url

    X counts the link as 23 characters, so the hook is not crushed by a long URL.
    """
    hashtags = (hashtags or "").strip()
    separator = 3 if hashtags else 2  # blank line, plus the line break before the url
    tag_weight = len(hashtags) + (1 if hashtags else 0)
    max_body_len = min(220, X_LIMIT - X_URL_WEIGHT - tag_weight - separator)
    max_body_len = max(80, max_body_len)

    audience = {
        "Anime": "anime fans",
        "Manga": "manga readers",
        "Movies": "movie fans",
        "TV Shows": "TV fans",
        "Games": "people who play games",
        "Tech": "developers",
    }.get(category, "fans")

    system_prompt = (
        f"You write posts for an X account followed by {audience}. "
        "The reader should understand the news in two seconds and want to reply.\n"
        "STRICT RULES:\n"
        f"1. Output at most {max_body_len} characters.\n"
        "2. Line 1 is a hook: the single most specific fact, name, number, or date. "
        "It must be true to the article. Do not restate the headline as a label.\n"
        "3. Then a blank line, then one short sentence that adds a new fact. Do not restate the hook.\n"
        "4. Use a name, title, date, or number from the source. Never be vague.\n"
        "5. Complete sentences only. Do not use em dashes, hashtags, URLs, or emojis.\n"
        "6. Do not start with Breaking, Just in, Exciting, Wow, or Source.\n"
        "7. Do not invent quotes, dates, or reactions.\n"
        "8. If space is tight, keep the hook and one sentence.\n"
        "Example shape, do not copy this topic:\n"
        "Sony just showed a black-and-red Spider-Man suit with no web pattern.\n\n"
        "The photos are from the New York set, and the studio has not confirmed the plot."
    )

    context = full_content[:2000] if full_content else description[:500]
    user_prompt = (
        f"Title: {title}\n\n"
        f"Source details: {context or 'None beyond the title.'}\n\n"
        f"Write the post body. Max {max_body_len} characters."
    )

    body = _clean_tweet_body(await _groq_chat(system_prompt, user_prompt, max_tokens=180))

    if not body:
        body = title if len(title) <= max_body_len else title[:max_body_len].rsplit(" ", 1)[0]

    body = _shape_for_x(_trim_to_sentence(body, max_body_len))

    if hashtags:
        tweet = f"{body}\n\n{hashtags}\n{url}"
    else:
        tweet = f"{body}\n\n{url}"

    x_count = len(body) + separator + tag_weight + X_URL_WEIGHT
    print(f"📏 Body: {len(body)} chars | Hashtags: {tag_weight} | X-weighted total: {x_count}")
    return tweet


async def generate_deepdive_thread(topic: str, article_title: str, article_url: str,
                                    reddit_snippets: list[str], wiki_context: str, full_content: str = "") -> list[str]:
    """
    Generates a 2-3 tweet thread for a TRENDING topic, weaving in fan
    theories (from Reddit) and lore/history (from wiki) instead of just
    summarizing the news article.

    Returns a list of tweet strings (already numbered, e.g. "1/3 ...").
    Falls back to a single-tweet summary if generation fails.
    """
    reddit_block = "\n".join(f"- {s}" for s in reddit_snippets[:5]) or "None found."
    wiki_block = wiki_context[:500] if wiki_context else "None found."
    article_block = full_content[:2000] if full_content else "None found."

    system_prompt = (
        "You are a social media writer for an entertainment fan account. "
        "A topic is TRENDING right now — write a short Twitter/X THREAD "
        "(2-3 tweets) that goes deeper than a headline: connect it to fan "
        "theories and relevant history/lore, in your own words. "
        "STRICT RULES:\n"
        "1. Never quote sources verbatim — paraphrase everything, always.\n"
        "2. Each tweet must be 260 characters or less.\n"
        "3. Prefix each tweet with its position, e.g. '1/3 '.\n"
        "4. Tweet 1 opens with one specific fact a fan would reply to, then why it matters. No 'Breaking' label.\n"
        "5. Tweet 2 = a theory or connection fans are making (from Reddit context), in your own words.\n"
        "6. Tweet 3 (if used) = relevant history/lore tying it together, in your own words.\n"
        "7. Return ONLY a JSON array of strings, no prose, no markdown fences."
    )

    user_prompt = (
        f"Trending topic: {topic}\n"
        f"News: {article_title}\n\n"
        f"Full article context (use for hook tweet specifics):\n{article_block}\n\n"
        f"Reddit discussion snippets (paraphrase, do not quote):\n{reddit_block}\n\n"
        f"Lore/history context (paraphrase, do not quote):\n{wiki_block}\n\n"
        "Write the thread as a JSON array of tweet strings."
    )

    raw = await _groq_chat(system_prompt, user_prompt, max_tokens=400)

    tweets = []
    if raw:
        cleaned = raw.strip().strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, list):
                tweets = [t.strip() for t in parsed if isinstance(t, str) and t.strip()]
        except Exception:
            print("⚠️ Deep-dive thread: could not parse JSON, falling back")

    if not tweets:
        # Fallback: single tweet, just the hook
        tweets = [f"🔥 {topic} is trending — {article_title}\n{article_url}"]
    else:
        # Make sure the article link lands somewhere in the thread
        tweets[-1] = f"{tweets[-1]}\n{article_url}"

    return tweets[:3]

async def generate_listicle_thread(title: str, url: str, list_items: list[str],
                                    full_content: str = "") -> list[str]:
    """
    For listicle articles: generates a short thread (2-4 tweets) that
    actually names real items from the list, instead of one generic
    tweet. Falls back to generate_tweet()-style single tweet if
    list_items is empty (extraction failed).
    """
    if not list_items:
        # Fall back to standard single tweet
        single = await generate_tweet(title, url, "", description="", full_content=full_content)
        return [single]
        
    items_block = "\n".join(f"- {item}" for item in list_items[:10])
    article_block = full_content[:2000] if full_content else "No additional context."

    system_prompt = (
        "You are a social media writer for an entertainment fan account. "
        "A new listicle/ranking article was just published — write a short Twitter/X THREAD "
        "(2-4 tweets) summarizing the top items from the list. "
        "STRICT RULES:\n"
        "1. Each tweet must be 260 characters or less.\n"
        "2. Prefix each tweet with its position, e.g. '1/3 '.\n"
        "3. Tweet 1 opens with the count and the most notable name on the list, not a generic headline.\n"
        "4. Tweet 2 = name the top 4-6 items as a compact numbered list.\n"
        "5. Tweet 3 (optional) = next batch of items, OR skip to the close if not enough items.\n"
        "6. Final tweet = 'Full ranked list: {url}' (literally write '{url}', it will be replaced).\n"
        "7. Return ONLY a JSON array of strings, no prose, no markdown fences."
    )

    user_prompt = (
        f"Title: {title}\n\n"
        f"Extracted List Items (top items):\n{items_block}\n\n"
        f"Full article context (use for flavor):\n{article_block}\n\n"
        "Write the thread as a JSON array of tweet strings."
    )

    raw = await _groq_chat(system_prompt, user_prompt, max_tokens=400)

    tweets = []
    if raw:
        cleaned = raw.strip().strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, list):
                tweets = [t.strip() for t in parsed if isinstance(t, str) and t.strip()]
        except Exception:
            print("⚠️ Listicle thread: could not parse JSON, falling back")

    if not tweets:
        single = await generate_tweet(title, url, "", description="", full_content=full_content)
        return [single]
        
    # Replace URL placeholder and validate lengths
    final_tweets = []
    for t in tweets:
        t = t.replace("{url}", url)
        if len(t) > 280:
            # Fallback cut if LLM hallucinates too long
            last_space = t[:280].rfind(" ")
            if last_space > 0:
                t = t[:last_space] + "…"
            else:
                t = t[:279] + "…"
        final_tweets.append(t)

    return final_tweets