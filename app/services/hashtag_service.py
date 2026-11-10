# ============================================================
# hashtag_service.py  —  Smart, franchise-aware hashtag generator
# ============================================================

import re

# Keyword → list of hashtags to append
FRANCHISE_TAGS = {
    # ── ANIME ──────────────────────────────────────────────
    "one piece":        ["#ONEPIECE", "#OnePiece", "#Luffy"],
    "dragon ball":      ["#DragonBall", "#DBZ", "#Goku"],
    "naruto":           ["#Naruto", "#Boruto", "#Shippuden"],
    "demon slayer":     ["#DemonSlayer", "#KimetsuNoYaiba"],
    "jujutsu kaisen":   ["#JujutsuKaisen", "#JJK"],
    "attack on titan":  ["#AttackOnTitan", "#SNK", "#AoT"],
    "my hero academia": ["#MyHeroAcademia", "#MHA", "#BNHA"],
    "bleach":           ["#Bleach", "#TYBW"],
    "fairy tail":       ["#FairyTail"],
    "fullmetal":        ["#FullmetalAlchemist", "#FMA"],
    "chainsaw man":     ["#ChainsawMan"],
    "spy x family":     ["#SpyXFamily"],
    "solo leveling":    ["#SoloLeveling"],
    "vinland saga":     ["#VinlandSaga"],
    "hunter x hunter":  ["#HunterXHunter", "#HxH"],
    "sword art online": ["#SwordArtOnline", "#SAO"],
    "tokyo ghoul":      ["#TokyoGhoul"],
    "re:zero":          ["#ReZero"],
    "made in abyss":    ["#MadeInAbyss"],
    "overlord":         ["#Overlord"],
    "black clover":     ["#BlackClover"],
    "tower of god":     ["#TowerOfGod"],
    "blue lock":        ["#BlueLock"],
    "haikyu":           ["#Haikyuu"],
    "mob psycho":       ["#MobPsycho100"],
    "one punch man":    ["#OnePunchMan", "#OPM"],
    "toriko":           ["#Toriko"],
    "inuyasha":         ["#Inuyasha"],
    "code geass":       ["#CodeGeass"],
    "evangelion":       ["#Evangelion", "#NGE"],

    # ── MANGA ──────────────────────────────────────────────
    "manga":            ["#Manga", "#MangaNews"],
    "chapter":          ["#NewChapter"],

    # ── MARVEL / MCU ───────────────────────────────────────
    "avengers":         ["#Avengers", "#MCU"],
    "iron man":         ["#IronMan", "#RDJ", "#TonyStark"],
    "captain america":  ["#CaptainAmerica"],
    "thor":             ["#Thor", "#MCU"],
    "spider-man":       ["#SpiderMan", "#Marvel"],
    "spider man":       ["#SpiderMan", "#Marvel"],
    "black panther":    ["#BlackPanther", "#Wakanda"],
    "doctor strange":   ["#DoctorStrange", "#MCU"],
    "guardians":        ["#GuardiansOfTheGalaxy"],
    "deadpool":         ["#Deadpool", "#Marvel"],
    "wolverine":        ["#Wolverine", "#Marvel"],
    "x-men":            ["#XMen", "#Marvel"],
    "x men":            ["#XMen", "#Marvel"],
    "dr. doom":         ["#DrDoom", "#MCU"],
    "dr doom":          ["#DrDoom", "#MCU"],
    "doom":             ["#DrDoom"],
    "fantastic four":   ["#FantasticFour", "#MCU"],
    "doomsday":         ["#AvengersDoomsday", "#MCU"],
    "secret wars":      ["#SecretWars", "#MCU"],
    "thunderbolts":     ["#Thunderbolts", "#MCU"],
    "shang-chi":        ["#ShangChi"],
    "black widow":      ["#BlackWidow", "#Marvel"],
    "loki":             ["#Loki", "#MCU"],
    "wanda":            ["#WandaVision", "#ScarletWitch"],
    "scarlet witch":    ["#ScarletWitch", "#Marvel"],
    "rdj":              ["#RDJ", "#IronMan", "#Marvel"],

    # ── DC ─────────────────────────────────────────────────
    "batman":           ["#Batman", "#DC"],
    "superman":         ["#Superman", "#DC"],
    "wonder woman":     ["#WonderWoman", "#DC"],
    "flash":            ["#TheFlash", "#DC"],
    "aquaman":          ["#Aquaman", "#DC"],
    "joker":            ["#Joker", "#DC"],
    "green lantern":    ["#GreenLantern", "#DC"],
    "justice league":   ["#JusticeLeague", "#DC"],
    "dcu":              ["#DCU", "#DC"],
    "james gunn":       ["#DCU", "#JamesGunn"],
    "shazam":           ["#Shazam", "#DC"],

    # ── STREAMING PLATFORMS ────────────────────────────────
    "netflix":          ["#Netflix"],
    "disney+":          ["#DisneyPlus"],
    "disney plus":      ["#DisneyPlus"],
    "hbo":              ["#HBO"],
    "prime video":      ["#PrimeVideo", "#Amazon"],
    "amazon":           ["#Amazon", "#PrimeVideo"],
    "apple tv":         ["#AppleTVPlus"],
    "hulu":             ["#Hulu"],
    "crunchyroll":      ["#Crunchyroll", "#Anime"],
    "funimation":       ["#Funimation", "#Anime"],

    # ── GAME / TECH ────────────────────────────────────────
    "playstation":      ["#PlayStation", "#PS5"],
    "xbox":             ["#Xbox"],
    "nintendo":         ["#Nintendo"],
    "game":             ["#Gaming"],
    "video game":       ["#VideoGames", "#Gaming"],

    # ── GENERIC CONTENT TYPES ──────────────────────────────
    "trailer":          ["#Trailer", "#NewTrailer"],
    "teaser":           ["#Teaser", "#NewTrailer"],
    "season":           ["#NewSeason"],
    "premiere":         ["#Premiere"],
    "box office":       ["#BoxOffice"],
    "review":           ["#Review"],
    "interview":        ["#Interview"],
    "awards":           ["#Awards"],
    "oscar":            ["#Oscars"],
    "anime":            ["#Anime", "#AnimeNews"],
    "movie":            ["#Movie", "#MovieNews"],
    "film":             ["#Film"],
    "series":           ["#Series"],
    "manga":            ["#Manga"],
}

# Used only when the title matches no franchise. Broad tags like
# #Entertainment and #Trending do not help a post get found.
CATEGORY_TAGS = {
    "anime": "#Anime",
    "manga": "#Manga",
    "movies": "#Movies",
    "tv shows": "#TV",
    "games": "#Gaming",
    "tech": "#Tech",
}

# Two specific tags. More than that reads like a bot and hurts reach.
MAX_HASHTAGS = 2


def _keyword_in_title(keyword: str, title_lower: str) -> bool:
    if " " in keyword or "-" in keyword:
        return keyword in title_lower
    return re.search(r"\b" + re.escape(keyword) + r"\b", title_lower) is not None


def generate_hashtags(title: str, category: str = "") -> str:
    """
    Returns up to two hashtags a fan would actually search.
    Longest franchise match wins, so "jujutsu kaisen" beats a generic "anime" hit.
    """
    title_lower = title.lower()
    matches = []

    for keyword, tags in FRANCHISE_TAGS.items():
        if _keyword_in_title(keyword, title_lower):
            matches.append((len(keyword), tags))

    matches.sort(key=lambda item: item[0], reverse=True)

    collected: list[str] = []
    for _, tags in matches:
        for tag in tags:
            if tag not in collected:
                collected.append(tag)
            if len(collected) >= MAX_HASHTAGS:
                return " ".join(collected[:MAX_HASHTAGS])

    if not collected:
        fallback = CATEGORY_TAGS.get((category or "").lower())
        if fallback:
            collected.append(fallback)

    return " ".join(collected[:MAX_HASHTAGS])