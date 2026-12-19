"""
Trend feed
──────────
What people are searching for right now, from Google Trends' public RSS feed
(India and the US; no key, free). A story that matches a current trend gets
a higher draft score and is written up first, because X's ranking favours
posts people engage with right away, and a trending topic has readers
already looking for it.

X's own trends list is not used: the official API for it is paid, and
scraping X risks the accounts.

Matching an article to a trend:
  - the trend's search term appears in the title (every word of it, or one
    distinctive word of 5+ letters for one-word trends), or
  - the title is the same story as one of the news headlines Google lists
    under that trend.
"""

import asyncio
import html
import re
import time
from xml.etree import ElementTree

import httpx

from app.services.text_utils import is_same_story

GEOS = ["IN", "US"]
FEED_URL = "https://trends.google.com/trending/rss?geo={geo}"
CACHE_SECONDS = 30 * 60

_cache: dict = {"at": 0.0, "trends": []}
_lock = asyncio.Lock()

# One-word trends that are ordinary words match far too many headlines.
_COMMON_WORDS = {
    "taken", "today", "news", "live", "update", "weather", "results", "result", "score",
    "season", "trailer", "release", "movie", "match", "final", "game", "games", "series",
    "price", "launch", "online", "video", "election", "world", "india", "america",
}


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", (text or "").lower())


def _local(tag: str) -> str:
    """Tag name without its XML namespace: '{uri}news_item_title' -> 'news_item_title'."""
    return tag.rsplit("}", 1)[-1]


def _parse(xml: bytes, geo: str) -> list[dict]:
    """Each <item> is one trend; its <ht:news_item> children are the stories behind it."""
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError as e:
        print(f"⚠️ Google Trends feed ({geo}) unreadable:", repr(e))
        return []
    trends = []
    for item in root.iter("item"):
        term = (item.findtext("title") or "").strip()
        if not term:
            continue
        traffic, news = "", []
        for child in item:
            name = _local(child.tag)
            if name == "approx_traffic":
                traffic = (child.text or "").strip()
            elif name == "news_item":
                for field in child:
                    if _local(field.tag) == "news_item_title" and (field.text or "").strip():
                        news.append(html.unescape(field.text.strip()))
        trends.append({"term": term, "geo": geo, "traffic": traffic, "news_titles": news})
    return trends


async def _fetch_geo(client: httpx.AsyncClient, geo: str) -> list[dict]:
    try:
        res = await client.get(FEED_URL.format(geo=geo))
        res.raise_for_status()
    except Exception as e:
        print(f"⚠️ Google Trends feed ({geo}) unavailable:", repr(e))
        return []
    return _parse(res.content, geo)


async def current_trends() -> list[dict]:
    """Trends from every region, refreshed at most every 30 minutes. Never raises."""
    async with _lock:
        if _cache["trends"] and time.monotonic() - _cache["at"] < CACHE_SECONDS:
            return _cache["trends"]
        headers = {"User-Agent": "ai-news-agent/1.0 (trend matching)"}
        async with httpx.AsyncClient(timeout=15.0, headers=headers, follow_redirects=True) as client:
            results = await asyncio.gather(*(_fetch_geo(client, geo) for geo in GEOS))
        trends = [t for geo_trends in results for t in geo_trends]
        if trends:
            _cache.update(at=time.monotonic(), trends=trends)
            print(f"📈 Google Trends: {len(trends)} current trends ({', '.join(GEOS)})")
        return trends or _cache["trends"]


def _term_in_title(term: str, title_words: set[str]) -> bool:
    # Filler words ("today", "live", "news") are left out: "spacex launch
    # today" should match a headline about the SpaceX launch.
    words = [w for w in _words(term) if (len(w) > 2 or w.isdigit()) and w not in _COMMON_WORDS]
    if not words:
        return False
    if len(words) == 1:
        word = words[0]
        return len(word) >= 5 and word in title_words
    return all(w in title_words for w in words)


def match_trend(title: str, trends: list[dict]) -> str:
    """The trend's search term this story is about, or "" when it matches none."""
    title_words = set(_words(title))
    for trend in trends:
        if _term_in_title(trend["term"], title_words):
            return trend["term"]
    for trend in trends:
        if any(is_same_story(title, news) for news in trend["news_titles"]):
            return trend["term"]
    return ""
