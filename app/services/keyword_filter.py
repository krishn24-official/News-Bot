# Movie + Entertainment related keywords

KEYWORDS = [
    # Release content
    "trailer",
    "official trailer",
    "teaser",
    "poster",
    "first look",
    "motion poster",
    "song release",
    "new song",
    "release date",
    "worldwide release",

    # Movie updates
    "movie",
    "film",
    "sequel",
    "part 2",
    "chapter 2",
    "spin-off",
    "remake",

    # Casting news
    "star cast",
    "cast",
    "starring",
    "joins the cast",
    "directed by",
    "produced by",

    # Franchise names (add what you like)
    "marvel",
    "dc",
    "avengers",
    "spider-man",
    "batman",
    "superman",
    "anime",
    "netflix",
    "ott",

    # Industry terms
    "box office",
    "collection",
    "budget",
    "cinema",
]

NEWS_KEYWORDS = [
    "trailer",
    "teaser",
    "announcement",
    "revealed",
    "first look",
    "release date",
    "cast",
    "casting",
    "production",
    "rumor",
    "rumoured",
    "leak",
    "report",
    "confirmed",
    "season",
    "movie",
    "film",
]

QUESTION_PATTERNS = [
    "what are",
    "what is",
    "recommend",
    "any suggestions",
    "favorite",
    "which movie",
    "which anime",
    "should i watch",
    "best anime",
    "best movies",
]

SPOILER_KEYWORDS = [
    "spoiler",
    "chapter leak",
    "manga spoilers",
    "raw scans",
    "ending explained",
]


def filter_news(articles):

    filtered = []

    for article in articles:

        title = article.get("title", "").lower()
        if not title:
            continue

        # 🚫 Skip questions / discussions
        if any(q in title for q in QUESTION_PATTERNS):
            continue

        # 🚫 Skip spoilers
        if any(s in title for s in SPOILER_KEYWORDS):
            continue

        # ✅ Allow real news or rumors
        if any(k in title for k in NEWS_KEYWORDS):
            filtered.append(article)

    return filtered