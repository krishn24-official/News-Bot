TRENDING_TAGS = [
    "#AnimeNews",
    "#MovieNews",
    "#Anime",
    "#Movies",
    "#Trailer",
    "#Breaking",
]

def generate_hashtags(title):

    tags = TRENDING_TAGS.copy()

    title_lower = title.lower()

    if "anime" in title_lower:
        tags.append("#AnimeCommunity")

    if "trailer" in title_lower:
        tags.append("#NewTrailer")

    if "netflix" in title_lower:
        tags.append("#Netflix")

    if "marvel" in title_lower:
        tags.append("#Marvel")

    if "one piece" in title_lower:
        tags.append("#OnePiece")

    return " ".join(tags[:6])