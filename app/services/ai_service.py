import asyncio
import httpx
import json
import os
import re
import time

from app.services.text_utils import _normalize_key

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY is not set in environment variables")


# Groq limits each model separately (tokens per minute and per day). When the
# first model's daily budget is gone, the next one takes over.
GROQ_MODELS = [
    m.strip() for m in
    (os.getenv("GROQ_MODELS") or "qwen/qwen3.8-27b,openai/gpt-oss-120b,openai/gpt-oss-20b").split(",")
    if m.strip()
]
_blocked_until: dict[str, float] = {}   # model -> time.monotonic() when it may be used again

# One request at a time, so a burst of articles does not use up a minute's
# tokens in a few seconds.
_groq_lock = asyncio.Lock()


def _available_models() -> list[str]:
    now = time.monotonic()
    return [m for m in GROQ_MODELS if _blocked_until.get(m, 0) <= now]


def groq_exhausted() -> bool:
    """True when every model is out of its daily budget. The pipeline stops then."""
    return not _available_models()


_failed_calls = 0


def groq_failures() -> int:
    """
    How many Groq calls have failed (no answer from any model) since startup.
    The pipeline compares it before and after writing a post: a post that is
    missing because Groq failed is retried later, one the model botched is not.
    """
    return _failed_calls


async def _groq_chat(system_prompt: str, user_prompt: str, max_tokens: int = 200) -> str:
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    for model in _available_models():
        data = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_prompt},
            ],
            "temperature": 0.6,
            "max_tokens": max_tokens,
        }
        if model.startswith("openai/gpt-oss"):
            # Reasoning models think before answering; keep it short and out of the reply.
            data.update(reasoning_effort="low", include_reasoning=False, max_tokens=max_tokens + 600)

        for attempt in range(4):
            try:
                async with _groq_lock:
                    async with httpx.AsyncClient(timeout=45.0) as client:
                        response = await client.post(url, headers=headers, json=data)
                response.raise_for_status()
                result = response.json()
                content = result["choices"][0]["message"].get("content") or ""
                return re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()

            except httpx.HTTPStatusError as e:
                if e.response.status_code != 429:
                    print(f"❌ GROQ HTTP ERROR ({model}):", e.response.text[:300])
                    break
                wait, daily = _retry_after(e.response)
                if daily:
                    _blocked_until[model] = time.monotonic() + wait
                    print(f"⛔ GROQ daily limit for {model}, paused for {wait / 60:.0f} min")
                    break
                print(f"⏳ GROQ rate limit ({model}), waiting {wait:.0f}s")
                await asyncio.sleep(wait)
            except Exception as e:
                print(f"❌ GROQ UNKNOWN ERROR ({model}):", str(e))
                break
    global _failed_calls
    _failed_calls += 1
    return ""


def _duration_seconds(text: str) -> float | None:
    """Groq reset values look like '247ms', '7.66s', '1m2.5s', '4h6m14.4s'."""
    parts = re.findall(r"([\d.]+)(ms|h|m|s)", text or "")
    if not parts:
        return None
    return sum(float(v) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[u] for v, u in parts)


def _retry_after(response: httpx.Response) -> tuple[float, bool]:
    """
    (seconds to wait, is it a daily limit). A daily limit is not worth
    waiting for inside a cycle; the model is paused and the next one used.
    """
    headers = response.headers
    try:
        wait = float(headers.get("retry-after", ""))
    except ValueError:
        wait = _duration_seconds(headers.get("x-ratelimit-reset-tokens", "")) or 20.0
    text = response.text.lower()
    if "per day" in text or "(tpd)" in text or "(rpd)" in text or headers.get("x-ratelimit-remaining-requests") == "0":
        reset = _duration_seconds(headers.get("x-ratelimit-reset-requests", "")) if "(rpd)" in text else None
        return max(wait, reset or 0, 300.0), True
    if wait > 90:
        return wait, True
    return min(max(wait, 2.0) + 1.0, 65.0), False


async def classify_and_extract(title: str, description: str = "") -> dict:
    """
    Single Groq call that returns BOTH the category and trend-trackable
    entities for an article. Replaces separate categorize_news() +
    extract_entities() calls to cut request volume.
    Returns: {"category": str, "entities": [{"key": str, "display": str}, ...],
              "failed": bool}
    failed is True when Groq gave no answer: the category is then unknown,
    not "Other", and the article must not be marked seen.
    """
    system_prompt = (
        "You are an entertainment/tech news classifier and entity extractor.\n"
        "Read the provided title and description, and return ONLY a JSON object (no prose, no markdown fences) with this shape:\n"
        '{"category": "<one of: Movies, TV Shows, Anime, Manga, Games, Tech, Other>",\n'
        ' "entities": ["<1-4 short specific entity/topic strings>"]}\n'
        "Category rules: Categorize it into EXACTLY ONE of the categories. "
        "If it is a video game, output 'Games'. If it is an anime series or movie, output 'Anime'. "
        "If it is a live-action film, output 'Movies'. If it is a live-action series, output 'TV Shows'. "
        "If it is a manga comic, output 'Manga'. If it is programming/software/tech industry news, output 'Tech'. "
        "Business news about studios, film or TV productions, or AI and technology used to make films or shows "
        "is 'Movies' or 'TV Shows', not 'Tech'.\n"
        "Entity rules: Extract 1-4 short strings — specific character names, "
        "franchise crossovers, matchups, or plot beats that fans would search "
        "or discuss. Prefer specific over generic: 'Thor vs Doctor Doom' is "
        "better than 'Marvel'. If nothing specific stands out, return an empty array []."
    )
    
    user_prompt = f"Title: {title}\nDescription: {description[:300]}\n\nJSON Output:"
    
    raw = await _groq_chat(system_prompt, user_prompt, max_tokens=150)
    
    default_result = {"category": "Other", "entities": [], "failed": False}

    if not raw:
        return {**default_result, "failed": True}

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

    if not isinstance(data, dict):
        return default_result
    category_raw = data.get("category", "")
    if not isinstance(category_raw, str):
        category_raw = ""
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
        
    return {"category": category, "entities": results[:4], "failed": False}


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
    ends = [m.start() for m in re.finditer(r"[.!?](?!\d)", body[:limit + 1]) if m.start() < limit]
    last = ends[-1] if ends else -1
    if last > limit // 3:
        return window[: last + 1].strip()
    cut = window.rsplit(" ", 1)[0].rstrip(",;: ")
    return cut.strip()


# Who reads each account, and how it talks.
ACCOUNT_VOICES = {
    "anime": (
        "anime and manga fans. Talk like a fan who has watched everything: studios, "
        "seasons, power scaling, adaptation quality, fan wars between series"
    ),
    "hollywood": (
        "Hollywood movie and TV fans. Talk like a film-Twitter regular: box office, "
        "casting, franchises, directors, streaming wars"
    ),
    "indian": (
        "Indian cinema fans across Bollywood, Tollywood, Kollywood and Mollywood. "
        "Talk like an Indian film-Twitter regular: box office numbers, star power, "
        "remakes, pan-India releases, OTT"
    ),
    "dev": (
        "software developers and tech people. Talk like a senior engineer with strong "
        "opinions: tools, AI, frameworks, layoffs, big-tech decisions, developer experience"
    ),
    "india_news": (
        "Indians who follow current affairs. Talk like a sharp, fair commentator on "
        "policy, economy, infrastructure, sports and civic life"
    ),
}

LANGUAGE_NAMES = {"en": "English", "hi": "Hindi (Devanagari script)"}


def account_language(account: str) -> str:
    """
    One language per account (X_LANG_<ACCOUNT>, default en). Under 50k
    followers, X shows a new post to strangers only if they read its
    language, so mixed Hinglish posts reach fewer people.
    """
    code = (os.getenv(f"X_LANG_{account.upper()}") or "en").strip().lower()
    return code if code in LANGUAGE_NAMES else "en"


def language_rule(account: str) -> str:
    name = LANGUAGE_NAMES[account_language(account)]
    return f"Write only in {name}. Do not mix in words from other languages.\n"


# Each style makes people want to reply without asking them to. Posts that ask
# for replies, likes, shares, or bookmarks get a bait label and lose reach.
#
# What X's ranking rewards (xai-org/x-algorithm, home-mixer/params/param.rs,
# defaults synced 2026-12-17): it predicts each reader's actions and adds them
# up with weights. Copying the link 20, quote 7, reply 5, share by DM 5,
# follow 4, share 2.1, repost 1, like 0.7, dwell 0.05. Against that:
# "not interested" -61.8, mute -58.8, block -31.2, report -234. So a post
# fans quote or send to a friend beats one they only like, and one post that
# feels off-topic or hostile to its readers costs more than dozens of likes.
TWEET_STYLES = {
    "hot_take": (
        "A confident, debatable opinion about this news that many fans will disagree with. "
        "State the fact, then take a clear side in one punchy line, the kind people quote "
        "to add their own view."
    ),
    "debate_question": (
        "State the fact, then ask one sharp either/or question specific to this news, the "
        "kind fans argue about anyway. Ask it plainly; never tell people to answer."
    ),
    "unpopular_opinion": (
        "Start with 'Unpopular opinion:' and give a contrarian but defensible take tied to "
        "this news. One line of reasoning."
    ),
    "prediction": (
        "State the fact, then make a bold, specific prediction about what happens next "
        "(box office, ratings, sales, the next season, the fallout). Stop there."
    ),
    "news_hook": (
        "Lead with the single most surprising fact, then add one more fact, then end with "
        "your one-line take on what it means."
    ),
    "share_fact": (
        "Lead with the one detail from the source a fan would send to a friend: a number, "
        "a record, a first, a name nobody expected. Say in one line why it matters, then "
        "add a short take."
    ),
}

# India news stays debate-worthy without inflaming identity groups.
STYLE_WEIGHTS = {
    "india_news": {"debate_question": 4, "news_hook": 3, "share_fact": 3, "prediction": 2, "hot_take": 1},
}
DEFAULT_STYLE_WEIGHTS = {
    "hot_take": 3, "debate_question": 3, "share_fact": 3, "unpopular_opinion": 1,
    "prediction": 1, "news_hook": 2,
}

GUARDRAILS = (
    "Hard limits, because breaking them gets the account limited or suspended:\n"
    "- Every fact must come from the source. Opinions must read as opinions.\n"
    "- Only name films, shows, people, studios, or products that appear in the source. "
    "Never bring in an outside title to compare with.\n"
    "- Do not mention a year unless the source gives it.\n"
    "- Never invent quotes, numbers, dates, deaths, arrests, leaks, or reactions.\n"
    "- No attacks on religion, caste, region, race, gender, or anyone's body or family.\n"
    "- Mock decisions, films, shows, tools, and takes. Never private people.\n"
    "- Never ask readers to reply, comment, like, repost, share, quote, bookmark, save, "
    "tag, follow, click, vote, or 'drop' anything. X labels that as bait and cuts reach.\n"
)

# Engagement bait X's spam check labels. A plain question is fine; telling
# people what to do with the post is not.
_BAIT_RE = re.compile(
    r"\b(?:reply|replies|comment(?:s|ing)?|retweet|repost|rt|share (?:this|it|if)|"
    r"quote (?:this|it)|bookmark|save this|tag (?:a|your|someone|them|me)|"
    r"follow (?:me|us|for)|like if|like this if|drop (?:a|an|your)|smash|"
    r"click|link in bio|let me know|sound off|tell me|vote|who agrees)\b",
    re.I,
)
# A dot before a digit is a decimal point ("2.5 crore"), not the end of a sentence.
_SENTENCE_RE = re.compile(r"(?:[^.!?\n]|\.(?=\d))+[.!?]*")


def find_bait(text: str) -> list[str]:
    return sorted({m.group(0).lower() for m in _BAIT_RE.finditer(text or "")})


def strip_bait(text: str) -> str:
    """Drops each sentence that asks readers to act on the post."""
    lines = []
    for line in (text or "").split("\n"):
        kept = [s.strip() for s in _SENTENCE_RE.findall(line) if s.strip() and not _BAIT_RE.search(s)]
        lines.append(" ".join(kept))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


_COMMON_CAPS = {
    "i", "ai", "ott", "x", "ok", "tv", "us", "uk", "ceo", "gst", "ipo", "ipos",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december",
    "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
    "japanese", "korean", "chinese", "indian", "american", "british", "english", "hindi",
    "tamil", "telugu", "malayalam", "kannada", "dub", "sub", "netflix", "season", "unpopular",
}
_NAME_RE = re.compile(r"(?<![.!?:\n]\s)(?<!^)\b([A-Z][\w'’\-]+)")


def outside_names(body: str, source_text: str) -> list[str]:
    """
    Capitalized words inside a sentence that the source never mentions.
    These are usually outside titles the model brought in to compare with
    ("a smarter play than Frieren"), which the article does not support.
    """
    source = source_text.lower()
    found = []
    for line in body.splitlines():
        for match in _NAME_RE.finditer(line.strip()):
            word = re.sub(r"['’]s$", "", match.group(1)).strip("-’'")
            key = word.lower()
            if len(key) < 3 or key in _COMMON_CAPS:
                continue
            if not re.search(r"\b" + re.escape(key) + r"\b", source) and word not in found:
                found.append(word)
    return found


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) > 2}


def _same_text(body: str, title: str) -> bool:
    """True when the post is basically the headline and adds nothing."""
    body_words, title_words = _words(body), _words(title)
    if not body_words:
        return True
    return len(body_words - title_words) <= 2


def clean_thread(tweets: list[str]) -> list[str]:
    """Removes bait sentences from every part of a thread and drops empty parts."""
    return [t for t in (strip_bait(t) if find_bait(t) else t for t in tweets) if t.strip()]


def pick_style(account: str) -> str:
    import random
    weights = STYLE_WEIGHTS.get(account, DEFAULT_STYLE_WEIGHTS)
    styles = list(weights)
    return random.choices(styles, weights=[weights[s] for s in styles], k=1)[0]


async def generate_tweet(title: str, url: str, hashtags: str,
                         description: str = "", full_content: str = "",
                         category: str = "", account: str = "",
                         style: str = "", include_link: bool = False, trend: str = "") -> str:
    """
    Drafts one X post built to make people stop and reply.
    trend: the Google Trends search term this story matched, if any. The post
    then names it the way people are searching for it.

    Shape:
      Hook line

      The take, question, or prediction

      #OneSpecificTag
      [source_url only when include_link is on]

    Links are off by default: X shows link posts to fewer people, and the API
    bills a post with a URL at a much higher rate. Telegram shows the source
    as a button instead.
    """
    hashtags = (hashtags or "").strip()
    tag_weight = len(hashtags) + 2 if hashtags else 0
    link_weight = X_URL_WEIGHT + 1 if include_link else 0
    max_body_len = max(100, min(240, X_LIMIT - tag_weight - link_weight))

    voice = ACCOUNT_VOICES.get(account) or ACCOUNT_VOICES["hollywood"]
    style = style if style in TWEET_STYLES else pick_style(account)

    from datetime import date
    system_prompt = (
        f"Today is {date.today():%d %B %Y}. "
        f"You run a fast-growing X account followed by {voice}.\n"
        "Goal: the reader stops scrolling, learns something the headline did not tell "
        "them, and wants to quote it with their own take, reply, or send it to a friend. "
        "A post people only like barely spreads.\n"
        f"Style for this post: {TWEET_STYLES[style]}\n\n"
        "Rules:\n"
        f"1. Output at most {max_body_len} characters, only the post text.\n"
        "2. Line 1 is the hook: a specific name, number, or fact. Never a vague label.\n"
        "3. Never just restate the headline. Pull the concrete details out of the source "
        "details: who exactly, what exactly, when, how much, which character, who voices "
        "or directs it. If a new character, cast member, or product is announced, name it "
        "and say what is known about it.\n"
        "4. A blank line, then your own take, question, or prediction. It must be an "
        "opinion a fan could disagree with, not a summary.\n"
        "5. Sound like a person, not a news wire. Short sentences. Contractions are fine.\n"
        "6. No hashtags, URLs, em dashes, or 'Breaking', 'Just in', 'Exciting', 'Wow'.\n"
        "7. At most one emoji, only if it adds punch.\n"
        "8. Do not write 'Thoughts?' or 'What do you think?'.\n"
        "9. Stay squarely on what these readers follow. Do not sneer at the fans, pile on "
        "negativity, or outrage for its own sake: readers who tap 'Not interested' or mute "
        "cost the account far more reach than likes earn. Argue about the work, not the people.\n"
        "10. The best post has one specific detail people want to pass on, plus a take "
        "they want to answer.\n"
        + (f"11. This topic is trending in search right now as '{trend}'. Name it the way "
           "people search for it, in line 1, if the source supports it.\n" if trend else "")
        + language_rule(account)
        + GUARDRAILS
    )

    context = full_content[:1800] if full_content else description[:800]
    user_prompt = (
        f"Title: {title}\n\n"
        f"Source details: {context or 'None beyond the title.'}\n\n"
        f"Write the post. Max {max_body_len} characters."
    )

    body = _clean_tweet_body(await _groq_chat(system_prompt, user_prompt, max_tokens=220))

    # Names the article never mentions: rewrite once, then fall back to a plain hook.
    source_text = f"{title}\n{context}"
    extra = outside_names(body, source_text) if body else []
    if extra:
        print(f"🔁 Post named things not in the source ({', '.join(extra)}), rewriting")
        retry_prompt = (
            f"{user_prompt}\n\nDo not mention {', '.join(extra)}. "
            "Use only names that appear in the title or source details."
        )
        body = _clean_tweet_body(await _groq_chat(system_prompt, retry_prompt, max_tokens=220))
        if body and outside_names(body, source_text) and style != "news_hook":
            return await generate_tweet(title, url, hashtags, description, full_content,
                                        category, account, "news_hook", include_link, trend)

    # Asking for replies, likes, or shares gets the post labelled as bait.
    bait = find_bait(body) if body else []
    if bait:
        print(f"🔁 Post asked readers to act ({', '.join(bait)}), rewriting")
        retry_prompt = (
            f"{user_prompt}\n\nDo not use the words {', '.join(bait)}. "
            "Do not tell readers to do anything; give your take and stop."
        )
        retry = _clean_tweet_body(await _groq_chat(system_prompt, retry_prompt, max_tokens=220))
        body = retry if retry and not find_bait(retry) else strip_bait(retry or body)

    # A post that only repeats the headline is worse than no post: the
    # pipeline skips it and the dashboard never shows it.
    if not body or _same_text(body, title):
        print("⚠️ No usable post from the model, skipping this article")
        return ""

    # Too long: ask for a shorter version once, rather than cutting the take off.
    if len(body) > max_body_len:
        shorter = _clean_tweet_body(await _groq_chat(
            system_prompt,
            f"{user_prompt}\n\nThis draft is {len(body)} characters, too long:\n{body}\n\n"
            f"Rewrite it under {max_body_len - 15} characters. Keep the key detail and the take.",
            max_tokens=220,
        ))
        if shorter and len(shorter) < len(body) and not find_bait(shorter):
            body = shorter

    body = _shape_for_x(_trim_to_sentence(body, max_body_len))

    parts = [body]
    tail = "\n".join(p for p in [hashtags, url if include_link else ""] if p)
    if tail:
        parts.append(tail)
    tweet = "\n\n".join(parts)

    x_count = len(body) + tag_weight + link_weight
    print(f"📏 Style: {style} | Body: {len(body)} chars | X-weighted total: {x_count}")
    return tweet


async def generate_deepdive_thread(topic: str, article_title: str, article_url: str,
                                    reddit_snippets: list[str], wiki_context: str, full_content: str = "",
                                    account: str = "") -> list[str]:
    """
    Generates a 2-3 tweet thread for a TRENDING topic, weaving in fan
    theories (from Reddit) and lore/history (from wiki) instead of just
    summarizing the news article.

    Returns a list of tweet strings (already numbered, e.g. "1/3 ...").
    Returns [] when generation fails, so nothing headline-only goes out.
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
        "4. Tweet 1 opens with one specific fact fans care about, then why it matters. No 'Breaking' label.\n"
        "5. Tweet 2 = a theory or connection fans are making (from Reddit context), in your own words.\n"
        "6. Tweet 3 (if used) = relevant history/lore tying it together, in your own words.\n"
        "7. The last tweet ends with your own take on which side is right.\n"
        "8. Return ONLY a JSON array of strings, no prose, no markdown fences.\n"
        + language_rule(account)
        + GUARDRAILS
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

    tweets = clean_thread(tweets)[:3]
    if not tweets:
        print(f"⚠️ Deep-dive thread for '{topic}' failed, skipping it")
        return []
    # The link goes on the last post; x_poster strips it unless X_INCLUDE_LINKS is on.
    tweets[-1] = f"{tweets[-1]}\n{article_url}"
    return tweets

async def generate_listicle_thread(title: str, url: str, list_items: list[str],
                                    full_content: str = "", account: str = "") -> list[str]:
    """
    For listicle articles: generates a short thread (2-4 tweets) that
    actually names real items from the list, instead of one generic
    tweet. Falls back to generate_tweet()-style single tweet if
    list_items is empty (extraction failed).
    """
    if not list_items:
        # Fall back to standard single tweet
        single = await generate_tweet(title, url, "", description="", full_content=full_content,
                                      account=account)
        return [single] if single else []
        
    items_block = "\n".join(f"- {item}" for item in list_items[:10])
    article_block = full_content[:2000] if full_content else "No additional context."

    system_prompt = (
        "You are a social media writer for an entertainment fan account. "
        "A new listicle/ranking article was just published — write a short Twitter/X THREAD "
        "(2-4 tweets) summarizing the top items from the list. "
        "STRICT RULES:\n"
        "1. Each tweet must be 260 characters or less.\n"
        "2. Prefix each tweet with its position, e.g. '1/3 '.\n"
        "3. Tweet 1 opens with the count and the most surprising placement on the list, not a generic headline.\n"
        "4. Tweet 2 = name the top 4-6 items as a compact numbered list.\n"
        "5. Tweet 3 (optional) = next batch of items, OR skip to the close if not enough items.\n"
        "6. Final tweet = one line calling out the most arguable placement, and say which entry you think deserved that spot.\n"
        "7. Return ONLY a JSON array of strings, no prose, no markdown fences.\n"
        + language_rule(account)
        + GUARDRAILS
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

    tweets = clean_thread(tweets)
    if not tweets:
        single = await generate_tweet(title, url, "", description="", full_content=full_content,
                                      account=account)
        return [single] if single else []
        
    # The link goes on the last post; x_poster strips it unless X_INCLUDE_LINKS is on.
    tweets[-1] = f"{tweets[-1]}\n{url}"
    final_tweets = []
    for t in tweets:
        t = t.replace("{url}", "").strip()
        if len(t) > 280:
            # Fallback cut if LLM hallucinates too long
            last_space = t[:280].rfind(" ")
            if last_space > 0:
                t = t[:last_space] + "…"
            else:
                t = t[:279] + "…"
        final_tweets.append(t)

    return final_tweets