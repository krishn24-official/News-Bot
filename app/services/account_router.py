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

def classify_account(category: str, title: str, description: str, source: str = "") -> str:
    """
    Classifies the article into one of the 4 account destinations:
    'anime', 'hollywood', 'indian', 'dev', or 'unrouted'.
    """
    if source in ["Bollywood Hungama", "Pinkvilla", "Filmfare", "Koimoi"]:
        return "indian"

    category_lower = category.lower()
    
    if category_lower in ["anime", "manga"]:
        return "anime"
    
    if category_lower in ["movies", "tv shows"]:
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
