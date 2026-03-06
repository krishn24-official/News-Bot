import httpx
import os

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY is not set in environment variables")


async def summarize_news(title: str):

    # Skip AI if title already short
    if len(title) < 80:
        return title

    url = "https://api.groq.com/openai/v1/chat/completions"

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }

    data = {
        "model": "llama-3.1-8b-instant",
        "messages": [
            {
                "role": "system",
                "content": "You are a professional news summarizer."
            },
            {
                "role": "user",
                "content": f"Summarize this news in 2 short lines:\n\n{title}"
            }
        ],
        "temperature": 0.5,
        "max_tokens": 120
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, headers=headers, json=data)

            response.raise_for_status()

            result = response.json()

            print("🧠 GROQ RESPONSE:", result)

            return result["choices"][0]["message"]["content"]

    except httpx.HTTPStatusError as e:
        print("❌ GROQ HTTP ERROR:", e.response.text)
        return "AI summary unavailable."

    except Exception as e:
        print("❌ GROQ UNKNOWN ERROR:", str(e))
        return "AI summary unavailable."