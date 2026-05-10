import feedparser
import httpx
import json
import time
import re

from datetime import datetime, timedelta, timezone
from app.services.date_utils import normalize_datetime, parse_published_entry


CHANNELS = {

    "IGN": "UCKy1dAqELo0zrOtPkf0eTMw",
    "GameSpot": "UC5CE6nbu1tjSGha-a_cHAFA",
    "PlayStation": "UCBsbrudhKRrT9zs8iNOEjjw",
    "Xbox": "UCydtMNspoPAlqBjFSGnigSw",
    "Nintendo": "UCgK_2VQWwigtTr_5TviGy2w",
    "Eurogamer": "UCciKycgzURdymx-GRSY2_dA",
    "PC Gamer": "UCgaPRP68bbyHnfkPhWWBrNw",

    # 🎮 Game Publishers
    "Bandai Namco": "UCUfPqBj40lJtfAf78WtEGlQ",
    "Ubisoft": "UCBMvc6jvuTxH6TNo9ThpYjg",
    "Square Enix": "UCH3sMKVJ2P7hm7ROBy5FHJg",
    "Capcom": "UCbReH8gzVeGr6wuQHEOiHFA",
    "Epic Games": "UC5Qk8mWBwtMyEj7iQQYRk1A",
    "SEGA": "UCWfXR0-F7MI-TbqikgEdJc",

    # 📚 Manga / Anime Publishers
    "Shonen Jump": "UC47AYUs8AVU1QsT5LhpXjaw",
    "Kodansha": "UCo-Z2r9KeM1uv11uLdnsBMg",
    "VIZ Media": "UCcckdFKX9yMZBiTDb7HNmhw",
    "Aniplex USA": "UCDb0peSmF5rLX7BvuTcJfCw",
    "Toei Animation": "UCLhgIX2L5ZCaWdlaxR_oTAg",

    # 🎥 Anime Streaming
    "Crunchyroll": "UC6pGDc4bFGD1_36IKv3FnYg",
    "Netflix Anime": "UCWOA1ZGywLbqmigxE4Qlvuw",
    "Muse Asia": "UCGbshtvS9t-8CW11W7TooQg",
    "Ani-One Asia": "UC0wNSTMWIL3qaorLx0jie6A",

    # 📺 Streaming Platforms
    "Netflix": "UCGie8GMlUo3kBKIopdvumVQ",
    "Prime Video": "UCyouSlyNTfwX_pnGvlfIL3Q",
    "Disney+": "UC_5niPa-d35gg88HaS7RrIw",
    "Apple TV+": "UC1Myj674wRVXB9I4c6Hm5zA",
    "HBO": "UCVTQuK2CaWaTgSsoNkn5AiQ",

    # 🎬 Movie Studios
    "Marvel": "UCxwitsUVNzwS5XBSC5UQV8Q",
    "DC": "UCiifkYAs_bq1pt_zbNAzYGg",
    "Warner Bros": "UCjmJDM5pRKbUlVIzDYYWb6g",
    "Sony Pictures": "UCP8AC-LXl5Jmp64IRIsdacg",
    "Universal Pictures": "UCq7OHvWO6Z3u-LztFdrcU-g",
    "Paramount Pictures": "UCF9imwPMSGz4Vq1NiTWCC7g",
    "Lionsgate": "UCFR6sruqEq52xEqjE84tq4A",
    "20th Century Studios": "UCi_MYg8bBEbfIHfLRxGd_Eg",
    "A24": "UCuPivVjnfNo4mb3Oog_frZg",

    # 🎬 Trailer Channels
    "Rotten Tomatoes Trailers": "UCE0Wkd9Jcn2-TNo5G8bLQrA",

    # 🇮🇳 Indian Studios
    "T-Series": "UChz5aEi3dfrDVC8-YJsMUDA",
    "Yash Raj Films": "UCbTLwN10NoCU4WDzLf1JMOA",
    "Hombale Films": "UCarJoVXH0T2pdtcHBu9J8Bw",
    "Dharma Productions": "UCKQKIY2YlI4L5QVg7hhfjrQ",
    "Mythri Movie Makers": "UCintIUOJEktQBfhEI9XXpuw",

    # 🇮🇳 OTT India
    "Netflix India": "UCim0ZIz8SAQGPvg4mJHG3JA",
    "Prime Video India": "UC4zWG9LccdWGUlF77LZ8toA",
    "Jio Studios": "UCcXQd6kHKm0b41x8zMVMmMg"
}

KEYWORDS = [
    "trailer",
    "official trailer",
    "teaser",
    "announcement",
    "first look"
]


def extract_text_from_runs(runs):
    if not runs:
        return ""

    texts = []
    for run in runs:
        if isinstance(run, dict):
            texts.append(run.get("text", ""))
        elif isinstance(run, str):
            texts.append(run)

    return "".join(texts).strip()


def parse_relative_time_text(text):
    if not text or not isinstance(text, str):
        return None

    text = text.lower().strip()
    now = datetime.now(timezone.utc)

    if "just now" in text or "seconds ago" in text or "a few seconds ago" in text:
        return now

    match = re.search(r"(\d+)\s*(second|minute|hour|day|week|month|year)s?\s+ago", text)
    if not match:
        return None

    value = int(match.group(1))
    unit = match.group(2)

    if unit == "second":
        delta = timedelta(seconds=value)
    elif unit == "minute":
        delta = timedelta(minutes=value)
    elif unit == "hour":
        delta = timedelta(hours=value)
    elif unit == "day":
        delta = timedelta(days=value)
    elif unit == "week":
        delta = timedelta(days=value * 7)
    elif unit == "month":
        delta = timedelta(days=value * 30)
    elif unit == "year":
        delta = timedelta(days=value * 365)
    else:
        return None

    return now - delta


def extract_yt_initial_data(html):
    match = re.search(r"(?:ytInitialData|window\[\"ytInitialData\"\]|window\.ytInitialData)\s*=\s*({.+?});", html, re.S)
    if not match:
        return None

    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return None


def find_all_dicts_by_key(container, key):
    if isinstance(container, dict):
        for k, v in container.items():
            if k == key:
                yield container
            yield from find_all_dicts_by_key(v, key)
    elif isinstance(container, list):
        for item in container:
            yield from find_all_dicts_by_key(item, key)


def get_thumbnail_url_from_renderer(renderer):
    if not isinstance(renderer, dict):
        return None

    thumbnails = None
    if isinstance(renderer.get("thumbnail"), dict):
        thumbnails = renderer["thumbnail"].get("thumbnails")
    elif isinstance(renderer.get("thumbnails"), list):
        thumbnails = renderer.get("thumbnails")
    elif isinstance(renderer.get("image"), dict):
        return get_thumbnail_url_from_renderer(renderer["image"])

    if not thumbnails:
        return None

    for item in reversed(thumbnails):
        if isinstance(item, dict) and item.get("url"):
            return item.get("url")

    return None


def extract_image_from_post(post_data):
    if not isinstance(post_data, dict):
        return None

    candidates = []
    attachment = post_data.get("backstageAttachment") or post_data.get("attachment") or post_data.get("backstageAttachments")
    if isinstance(attachment, dict):
        candidates = [attachment]
    elif isinstance(attachment, list):
        candidates = attachment

    for item in candidates:
        url = get_thumbnail_url_from_renderer(item)
        if url:
            return url

    # fallback: look anywhere for thumbnail lists inside the post
    for node in find_all_dicts_by_key(post_data, "thumbnails"):
        if isinstance(node, list):
            for thumb in reversed(node):
                if isinstance(thumb, dict) and thumb.get("url"):
                    return thumb.get("url")

    return None


def extract_ytcfg(html):
    match = re.search(r"ytcfg\.set\((\{.+?\})\);", html, re.S)
    if not match:
        return None

    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return None


def extract_community_posts(initial_data, channel_id, channel_name):
    if not isinstance(initial_data, dict):
        return []

    tabs = initial_data.get("contents", {})
    tabs = tabs.get("twoColumnBrowseResultsRenderer", {})
    tabs = tabs.get("tabs", [])

    community_tab = None
    for tab in tabs:
        tab_renderer = tab.get("tabRenderer")
        if not tab_renderer:
            continue

        title = tab_renderer.get("title")
        if isinstance(title, str) and title.lower() == "community":
            community_tab = tab_renderer
            break

        if tab_renderer.get("selected") and community_tab is None:
            community_tab = tab_renderer

    if not community_tab:
        return []

    content = community_tab.get("content", {})
    post_items = []

    rich_grid = content.get("richGridRenderer")
    if rich_grid:
        contents = rich_grid.get("contents", [])
        for item in contents:
            renderer = item.get("richItemRenderer")
            if not renderer:
                continue
            content_node = renderer.get("content", {})
            thread = content_node.get("backstagePostThreadRenderer")
            if not thread:
                continue
            post_data = thread.get("post", {}).get("backstagePostRenderer", {})
            if not post_data:
                continue
            post_items.append(post_data)
    else:
        section_list = content.get("sectionListRenderer", {})
        for section in section_list.get("contents", []):
            item_section = section.get("itemSectionRenderer", {})
            for item in item_section.get("contents", []):
                thread = item.get("backstagePostThreadRenderer")
                if not thread:
                    continue
                post_data = thread.get("post", {}).get("backstagePostRenderer", {})
                if not post_data:
                    continue
                post_items.append(post_data)

    article_list = []
    for post_data in post_items:
        post_id = post_data.get("postId") or post_data.get("id")
        title = extract_text_from_runs(post_data.get("contentText", {}).get("runs", []))
        if not title:
            title = post_data.get("title", "")
        title = sanitize_text(title)

        published_text = None
        published_time = post_data.get("publishedTimeText")
        if isinstance(published_time, dict):
            published_text = published_time.get("simpleText") or extract_text_from_runs(published_time.get("runs", []))
        elif isinstance(published_time, str):
            published_text = published_time

        published_at = parse_relative_time_text(published_text)
        if not published_at:
            continue

        url = f"https://www.youtube.com/post/{post_id}" if post_id else f"https://www.youtube.com/channel/{channel_id}/community"
        image_url = extract_image_from_post(post_data)

        article_list.append({
            "title": title,
            "url": url,
            "source": "youtube_community",
            "youtube_channel": channel_name,
            "channel_id": channel_id,
            "post_id": post_id,
            "description": title,
            "image_url": image_url,
            "published_at": published_at,
        })

    return article_list


def find_posts_tab_renderer(initial_data):
    if not isinstance(initial_data, dict):
        return None

    tabs = initial_data.get("contents", {})
    tabs = tabs.get("twoColumnBrowseResultsRenderer", {})
    tabs = tabs.get("tabs", [])

    for tab in tabs:
        tab_renderer = tab.get("tabRenderer")
        if not tab_renderer:
            continue

        title = tab_renderer.get("title")
        if isinstance(title, str) and title.lower() == "posts":
            return tab_renderer

    return None


def extract_community_posts_from_browse_response(browse_data, channel_id, channel_name):
    if not isinstance(browse_data, dict):
        return []

    tabs = browse_data.get("contents", {})
    tabs = tabs.get("twoColumnBrowseResultsRenderer", {})
    tabs = tabs.get("tabs", [])

    posts_tab = None
    for tab in tabs:
        tab_renderer = tab.get("tabRenderer")
        if not tab_renderer:
            continue
        title = tab_renderer.get("title")
        if isinstance(title, str) and title.lower() == "posts":
            posts_tab = tab_renderer
            break

    if not posts_tab:
        return []

    content = posts_tab.get("content", {})
    section_list = content.get("sectionListRenderer", {})
    articles = []

    for section in section_list.get("contents", []):
        item_section = section.get("itemSectionRenderer", {})
        for item in item_section.get("contents", []):
            thread = item.get("backstagePostThreadRenderer")
            if not thread:
                continue

            post_data = thread.get("post", {}).get("backstagePostRenderer", {})
            if not post_data:
                continue

            post_id = post_data.get("postId") or post_data.get("id")
            title = extract_text_from_runs(post_data.get("contentText", {}).get("runs", []))
            if not title:
                title = post_data.get("title", "")
            title = sanitize_text(title)

            published_text = None
            published_time = post_data.get("publishedTimeText")
            if isinstance(published_time, dict):
                published_text = published_time.get("simpleText") or extract_text_from_runs(published_time.get("runs", []))
            elif isinstance(published_time, str):
                published_text = published_time

            published_at = parse_relative_time_text(published_text)
            if not published_at:
                continue

            url = f"https://www.youtube.com/post/{post_id}" if post_id else f"https://www.youtube.com/channel/{channel_id}/community"
            image_url = extract_image_from_post(post_data)

            articles.append({
                "title": title,
                "url": url,
                "source": "youtube_community",
                "youtube_channel": channel_name,
                "channel_id": channel_id,
                "post_id": post_id,
                "description": title,
                "image_url": image_url,
                "published_at": published_at,
            })

    return articles


def sanitize_text(text: str) -> str:
    if not isinstance(text, str):
        return ""

    # Remove emoji / supplementary Unicode characters for now
    text = re.sub(r"[\U00010000-\U0010FFFF]", "", text)
    text = re.sub(r"[\uFE00-\uFE0F]", "", text)
    return text.strip()


def extract_description(entry) -> str:
    """
    Extracts and cleans description from a YouTube RSS entry.
    Looks for cast, director, music, release date info.
    Returns empty string if nothing useful found.
    """
    description = ""

    # Try different fields feedparser may populate
    if hasattr(entry, "summary"):
        description = entry.summary
    elif hasattr(entry, "description"):
        description = entry.description
    elif hasattr(entry, "content") and entry.content:
        description = entry.content[0].get("value", "")

    # Strip HTML tags
    description = re.sub(r"<[^>]+>", "", description).strip()
    description = sanitize_text(description)

    # Limit to first 500 chars to keep it relevant
    return description[:500] if description else ""


# -----------------------------
# 📺 RSS YouTube (accurate)
# -----------------------------
async def fetch_youtube_news():

    articles = []
    last_24_hours = 24 * 60 * 60

    for name, channel_id in CHANNELS.items():

        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"

        try:
            feed = feedparser.parse(url)

            for entry in feed.entries:
                published_at = parse_published_entry(entry)
                if not published_at:
                    continue

                if (time.time() - published_at.timestamp()) <= last_24_hours:
                    video_id = getattr(entry, "yt_videoid", None)
                    description = extract_description(entry)

                    articles.append({
                        "title": sanitize_text(entry.title),
                        "url": f"https://youtube.com/watch?v={video_id}" if video_id else getattr(entry, "link", ""),
                        "source": "youtube",
                        "youtube_id": video_id,
                        "description": description,
                        "published_at": published_at
                    })

        except Exception as e:
            print("YouTube RSS error:", e)

    community_articles = await fetch_youtube_community_posts()
    articles.extend(community_articles)

    print("YouTube RSS articles:", len(articles) - len(community_articles))
    print("YouTube community posts:", len(community_articles))
    print("Total YouTube articles:", len(articles))

    return articles


async def fetch_youtube_community_posts():
    articles = []
    last_24_hours = 24 * 60 * 60
    channels_with_posts = 0

    async with httpx.AsyncClient(timeout=20) as client:
        for name, channel_id in CHANNELS.items():
            try:
                channel_url = f"https://www.youtube.com/channel/{channel_id}"
                response = await client.get(channel_url, headers={"User-Agent": "Mozilla/5.0"})
                if response.status_code != 200:
                    print("YouTube community status:", name, channel_id, response.status_code)
                    continue

                ytcfg = extract_ytcfg(response.text)
                initial_data = extract_yt_initial_data(response.text)
                if ytcfg is None or initial_data is None:
                    print("YouTube community page missing ytcfg or initial_data:", name, channel_id)
                    continue

                posts_tab = find_posts_tab_renderer(initial_data)
                posts = []
                if posts_tab is not None:
                    browse_endpoint = posts_tab.get("endpoint", {}).get("browseEndpoint", {})
                    api_key = ytcfg.get("INNERTUBE_API_KEY")
                    context = ytcfg.get("INNERTUBE_CONTEXT")
                    if api_key and context and browse_endpoint:
                        payload = {
                            "context": context,
                            "browseId": browse_endpoint.get("browseId"),
                            "params": browse_endpoint.get("params"),
                        }
                        browse_response = await client.post(
                            f"https://www.youtube.com/youtubei/v1/browse?key={api_key}",
                            json=payload,
                            headers={"User-Agent": "Mozilla/5.0"},
                        )
                        if browse_response.status_code == 200:
                            browse_data = browse_response.json()
                            posts = extract_community_posts_from_browse_response(browse_data, channel_id, name)

                if not posts:
                    community_url = f"https://www.youtube.com/channel/{channel_id}/community"
                    response = await client.get(community_url, headers={"User-Agent": "Mozilla/5.0"})
                    if response.status_code == 200:
                        initial_data = extract_yt_initial_data(response.text)
                        if initial_data is not None:
                            posts = extract_community_posts(initial_data, channel_id, name)

                if not posts:
                    continue

                channels_with_posts += 1
                for post in posts:
                    published_at = post.get("published_at")
                    if not published_at:
                        continue
                    if (time.time() - published_at.timestamp()) <= last_24_hours:
                        articles.append(post)

            except Exception as e:
                print("YouTube community error:", name, channel_id, e)

    print(f"YouTube community posts: {len(articles)} from {channels_with_posts} channels")
    return articles


# -----------------------------
# ⚡ FAST YouTube detection
# -----------------------------
async def fetch_fast_youtube():

    articles = []

    async with httpx.AsyncClient(timeout=20) as client:

        for name, channel_id in CHANNELS.items():

            url = f"https://www.youtube.com/channel/{channel_id}/videos"

            try:

                response = await client.get(url)
                html = response.text

                videos = re.findall(r"watch\?v=(.{11})", html)
                unique_videos = list(dict.fromkeys(videos))[:5]

                for video_id in unique_videos:

                    articles.append({
                        "title": f"New video detected from {name}",
                        "url": f"https://youtube.com/watch?v={video_id}",
                        "source": "youtube_fast",
                        "youtube_id": video_id,
                        "description": "",   # no description available here
                        "published_at": normalize_datetime(time.time())
                    })

            except Exception as e:
                print("Fast YouTube error:", e)

    print("⚡ Fast YouTube:", len(articles))

    return articles