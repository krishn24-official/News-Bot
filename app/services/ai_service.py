import asyncio
import httpx
import os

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


async def categorize_news(title: str, description: str = "") -> str:
    """
    Categorizes the news into one of the specific fields.
    Categories: Movies, TV Shows, Anime, Manga, Games, Other
    """
    system_prompt = (
        "You are an entertainment news classifier. "
        "Read the provided title and description, and classify it into EXACTLY ONE of the following categories: "
        "Movies, TV Shows, Anime, Manga, Games, Other. "
        "Return ONLY the exact category name as a single string, with no additional text or punctuation. "
        "If it is a video game, output 'Games'. If it is an anime series or movie, output 'Anime'. "
        "If it is a live-action film, output 'Movies'. If it is a live-action series, output 'TV Shows'. "
        "If it is a manga comic, output 'Manga'."
    )
    
    user_prompt = f"Title: {title}\nDescription: {description[:300]}\n\nCategory:"
    
    category = await _groq_chat(system_prompt, user_prompt, max_tokens=10)
    
    # Clean up response
    valid_categories = ["Movies", "TV Shows", "Anime", "Manga", "Games", "Other"]
    
    category_clean = category.strip().strip('.').strip('"').strip("'")
    
    for valid in valid_categories:
        if valid.lower() in category_clean.lower():
            return valid
            
    return "Other"


async def generate_tweet(title: str, url: str, hashtags: str,
                         description: str = "") -> str:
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

    if description:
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
            # Cut at last word boundary
            body = body[:max_body_len].rsplit(" ", 1)[0]

    # Assemble full tweet
    tweet = f"{body}\n\n{hashtags}\n{url}"

    print(f"📏 Body: {len(body)} chars | Hashtags: {hashtag_len} | URL: {url_len} | Total: {len(tweet)}")
    return tweet