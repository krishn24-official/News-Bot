import re

INDIAN_ENTERTAINMENT_KEYWORDS = [
    "bollywood",
    "tollywood",
    "kollywood",
    "sandalwood",
    "mollywood",
    "hindi film",
    "tamil film",
    "telugu film",
    "malayalam film",
    "kannada film",
    "yash raj",
    "dharma productions",
    "t-series",
    "shah rukh khan",
    "salman khan",
    "aamir khan",
    "prabhas",
    "jr ntr",
    "ram charan",
    "allu arjun",
    "rajinikanth",
    "kamal haasan",
    "vijay",
    "ajith",
    "ss rajamouli",
    "hombale films",
    "mythri movie makers"
]

INDIC_SCRIPT = re.compile(r"[ऀ-෿]")

ENTERTAINMENT_SOURCES = {
    "Deadline", "Variety", "The Hollywood Reporter", "SlashFilm",
    "screenrant", "boxoffice", "entertainment_news",
}

INDIA_NEWS_SOURCES = {"The Hindu", "Indian Express", "NDTV", "Hindustan Times", "ESPNcricinfo"}

# Stories about death and violence are not posted as hot takes. Baiting
# replies on a tragedy gets the account reported and its reach cut.
TRAGEDY_WORDS = re.compile(
    r"\b(killed|killing|murder\w*|dead|death|dies|died|rape\w*|suicide|"
    r"accident|stampede|bodies|lynch\w*|riot\w*|blast|terror\w*|molest\w*)\b",
    re.I,
)


def classify_account(category: str, title: str, description: str, source: str = "") -> str:
    """
    Classifies the article into one of the account destinations:
    'anime', 'hollywood', 'indian', 'dev', 'india_news', or 'unrouted'.
    """
    if source in INDIA_NEWS_SOURCES:
        if TRAGEDY_WORDS.search(f"{title} {description[:300]}"):
            return "unrouted"
        return "india_news"

    if source in ["Bollywood Hungama", "Pinkvilla", "Filmfare", "Koimoi"]:
        return "indian"

    category_lower = category.lower()

    # Film and TV trade press: a story about AI, money, or tech in the film
    # business belongs to the film audience, whatever the classifier said.
    if source in ENTERTAINMENT_SOURCES and category_lower in ["tech", "other"]:
        category_lower = "movies"

    if category_lower in ["anime", "manga"]:
        return "anime"
    
    if category_lower in ["movies", "tv shows"]:
        # Titles in Hindi, Bengali, Gurmukhi, Gujarati, Odia, Tamil, Telugu,
        # Kannada, Malayalam, or Sinhala script are Indian cinema stories.
        if INDIC_SCRIPT.search(title):
            return "indian"
        text = (title + " " + description).lower()
        # Check against Indian entertainment keywords
        for keyword in INDIAN_ENTERTAINMENT_KEYWORDS:
            if re.search(r'\b' + re.escape(keyword) + r'\b', text):
                return "indian"
        return "hollywood"
        
    if category_lower in ["games", "tech"]:
        # TODO: I may want a 5th games-specific account later.
        # For now, games are routed to the dev account along with tech.
        return "dev"
        
    return "unrouted"
