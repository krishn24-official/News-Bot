# ============================================================
# hashtag_service.py  —  Smart, franchise-aware hashtag generator
# ============================================================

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

# Base tags always included (kept short to leave room for specific ones)
BASE_TAGS = ["#Entertainment", "#Trending"]

# Max hashtags in a tweet (X recommends ≤5–7)
MAX_HASHTAGS = 5


def generate_hashtags(title: str) -> str:
    """
    Returns a string of space-separated hashtags relevant to the article title.
    Always includes base tags; adds franchise/content-specific tags on top.
    """
    title_lower = title.lower()
    collected: list[str] = []

    for keyword, tags in FRANCHISE_TAGS.items():
        if keyword in title_lower:
            for tag in tags:
                if tag not in collected:
                    collected.append(tag)
            if len(collected) >= MAX_HASHTAGS:
                break

    # Fill remaining slots with base tags
    for tag in BASE_TAGS:
        if tag not in collected and len(collected) < MAX_HASHTAGS:
            collected.append(tag)

    return " ".join(collected[:MAX_HASHTAGS])