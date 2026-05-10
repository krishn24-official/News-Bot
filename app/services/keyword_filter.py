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
    return list(articles) if articles is not None else []