import asyncio
import httpx
import json
import os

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
        "model": "llama-3.1-8b-instant",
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
                return result["choices"][0]["message"]["content"].strip()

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


async def generate_tweet(title: str, url: str, hashtags: str,
                         description: str = "", full_content: str = "") -> str:
    """
    Generates a complete X (Twitter) tweet.

    Format:
      Clean Title

      1-2 sentence summary (MUST be complete sentences, no cutting off)

      #Tag1 #Tag2 #Tag3
      source_url

    Rules:
    - Body text (title + summary) must stay under 150 characters
      so hashtags and URL fit within 280 total
    - Never cut a sentence in the middle
    - Always end with a complete thought
    """

    # Calculate exactly how much space we have for the body
    # 280 total - URL length - hashtags length - 4 newlines
    url_len      = len(url)
    hashtag_len  = len(hashtags)
    overhead     = url_len + hashtag_len + 4   # 4 for \n\n and \n
    max_body_len = 280 - overhead

    system_prompt = (
        "You are a social media writer for an entertainment news X (Twitter) account. "
        "Write engaging, punchy content. "
        "STRICT RULES:\n"
        f"1. Your output must be {max_body_len} characters or less — this is critical\n"
        "2. Write COMPLETE sentences only — never cut a sentence in the middle\n"
        "3. Format: Line 1 = clean title. Line 2-3 = 1-2 complete sentences of context\n"
        "4. Do NOT include hashtags or URLs — those are added separately\n"
        "5. If you cannot fit a complete sentence, just write the title on line 1 and stop\n"
        "6. Better to write less than to cut a sentence halfway"
    )

    if full_content:
        user_prompt = (
            f"Title: {title}\n\n"
            f"Full article context: {full_content[:2000]}\n\n"
            f"Write the tweet body. Max {max_body_len} chars. Complete sentences only. "
            f"If the article lists specific items (names, titles, numbers), "
            f"include the most notable 1-2 of them specifically rather than being generic."
        )
    elif description:
        user_prompt = (
            f"Title: {title}\n\n"
            f"Extra details: {description[:300]}\n\n"
            f"Write the tweet body. Max {max_body_len} chars. Complete sentences only."
        )
    else:
        user_prompt = (
            f"Title: {title}\n\n"
            f"Write the tweet body. Max {max_body_len} chars. Complete sentences only."
        )

    body = await _groq_chat(system_prompt, user_prompt, max_tokens=120)

    if not body:
        # Fallback — use title only, clean it up
        body = title if len(title) <= max_body_len else title[:max_body_len].rsplit(" ", 1)[0]

    # Safety check — if body is still too long, trim at last complete sentence
    if len(body) > max_body_len:
        # Try to cut at last sentence ending
        for punct in [".", "!", "?"]:
            last = body[:max_body_len].rfind(punct)
            if last > max_body_len // 2:
                body = body[:last + 1]
                break
        else:
            # No good sentence break found — fall back to title only,
            # per rule 5 (never leave a dangling clause on the page)
            body = title if len(title) <= max_body_len else title[:max_body_len].rsplit(" ", 1)[0].rstrip(",;: ")

    # Assemble full tweet
    tweet = f"{body}\n\n{hashtags}\n{url}"

    print(f"📏 Body: {len(body)} chars | Hashtags: {hashtag_len} | URL: {url_len} | Total: {len(tweet)}")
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
        "4. Tweet 1 = the hook (what's happening + why it matters). Use the full article context for specifics.\n"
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
        "3. Tweet 1 = the hook (mention the count and topic).\n"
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