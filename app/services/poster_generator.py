"""
poster_generator.py
────────────────────
Generates all poster types:
  1. Character birthday poster
  2. VA birthday poster with character grid
  3. Hollywood actor poster with movie grid
  4. On This Day poster
"""

import httpx
import os
import re
from PIL import Image, ImageDraw, ImageFont
from io import BytesIO
from datetime import datetime


POSTER_DIR = "posters"
os.makedirs(POSTER_DIR, exist_ok=True)

W, H   = 800, 1000
MONTHS = ["","January","February","March","April","May","June",
          "July","August","September","October","November","December"]

# ── Image download headers — needed for AniList CDN and TMDb ──────────────────
IMAGE_HEADERS = {
    "User-Agent":      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer":         "https://anilist.co/",
    "Accept":          "image/webp,image/apng,image/*,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

# ── Color themes ───────────────────────────────────────────────────────────────
CATEGORY_COLORS = {
    "movie":   ((10, 10, 40),   (220, 180, 0)),
    "movies":  ((10, 10, 40),   (220, 180, 0)),
    "anime":   ((10, 10, 50),   (100, 180, 255)),
    "game":    ((10, 40, 10),   (80, 200, 80)),
    "music":   ((40, 10, 40),   (200, 80, 200)),
    "tech":    ((10, 30, 50),   (0, 180, 220)),
    "default": ((20, 20, 50),   (255, 180, 0)),
}

SERIES_COLORS = {
    "naruto":           ((30, 30, 80),  (255, 140, 0)),
    "one piece":        ((10, 60, 120), (255, 50, 50)),
    "demon slayer":     ((20, 10, 50),  (180, 30, 60)),
    "jujutsu kaisen":   ((15, 15, 15),  (100, 180, 255)),
    "dragon ball":      ((20, 60, 20),  (255, 200, 0)),
    "my hero academia": ((10, 10, 60),  (0, 150, 255)),
    "attack on titan":  ((30, 20, 10),  (180, 140, 80)),
    "bleach":           ((10, 10, 40),  (150, 200, 255)),
    "hunter x hunter":  ((10, 40, 10),  (100, 220, 100)),
    "fairy tail":       ((40, 10, 10),  (255, 100, 150)),
    "solo leveling":    ((10, 10, 30),  (100, 80, 255)),
    "chainsaw man":     ((40, 5, 5),    (220, 30, 30)),
    "code geass":       ((15, 5, 30),   (180, 0, 220)),
    "re:zero":          ((10, 10, 50),  (100, 150, 255)),
    "mcu":              ((10, 10, 40),  (220, 40, 40)),
    "marvel":           ((10, 10, 40),  (220, 40, 40)),
    "dc":               ((10, 10, 50),  (30, 100, 220)),
    "default":          ((20, 20, 50),  (255, 180, 0)),
}


# ── Utilities ──────────────────────────────────────────────────────────────────

def get_theme(label: str, color_map: dict) -> tuple:
    label_lower = (label or "").lower()
    for key, colors in color_map.items():
        if key in label_lower:
            return colors
    return color_map["default"]


async def download_image(url: str, size: tuple = None) -> Image.Image | None:
    if not url or not isinstance(url, str):
        print("⚠️ Invalid image URL:", url)
        return None

    for attempt in range(3):  # 🔥 increased retries
        try:
            async with httpx.AsyncClient(
                timeout=25,
                follow_redirects=True,
                headers=IMAGE_HEADERS
            ) as client:

                r = await client.get(url)

                print(f"🌐 Fetching: {url}")
                print(f"📡 Status: {r.status_code}")

                if r.status_code != 200:
                    continue

                content_type = r.headers.get("content-type", "")

                # 🔥 strict check
                if not content_type.startswith("image"):
                    print("⚠️ Not an image:", content_type)
                    continue

                img = Image.open(BytesIO(r.content)).convert("RGBA")

                # 🔥 safety resize
                if size:
                    img = img.resize(size, Image.LANCZOS)

                return img

        except Exception as e:
            print(f"❌ Attempt {attempt+1} failed: {e}")

    print(f"❌ Final image failure: {url}")
    return None


def circle_crop(img: Image.Image, size: int) -> Image.Image:
    img  = img.resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)
    out  = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, mask=mask)
    return out


def draw_gradient(img: Image.Image, bg: tuple, accent: tuple, intensity: float = 0.2):
    draw = ImageDraw.Draw(img)
    for i in range(img.height):
        t = i / img.height * intensity
        r = int(bg[0] + (accent[0] - bg[0]) * t)
        g = int(bg[1] + (accent[1] - bg[1]) * t)
        b = int(bg[2] + (accent[2] - bg[2]) * t)
        draw.line([(0, i), (img.width, i)], fill=(r, g, b))


def centered_text(draw, text: str, y: int, font, color, width: int):
    bbox = draw.textbbox((0, 0), text, font=font)
    x    = (width - (bbox[2] - bbox[0])) // 2
    draw.text((x, y), text, font=font, fill=color)


def get_font(size: int):
    for path in [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Arial.ttf",
    ]:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def safe_name(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]", "_", s)


def wrap_text(text: str, max_chars: int) -> list[str]:
    words, lines, line = text.split(), [], ""
    for word in words:
        if len(line) + len(word) + 1 <= max_chars:
            line += ("" if not line else " ") + word
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def paste_circle_with_ring(base: Image.Image, circle_img: Image.Image,
                            x: int, y: int, size: int, accent: tuple) -> Image.Image:
    ring = Image.new("RGBA", (size + 16, size + 16), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse((0, 0, size + 15, size + 15), outline=accent, width=6)
    base_rgba = base.convert("RGBA")
    base_rgba.paste(circle_img, (x, y), circle_img)
    base_rgba.paste(ring, (x - 8, y - 8), ring)
    return base_rgba.convert("RGB")


def draw_placeholder_circle(draw, cx: int, cy: int, size: int,
                              accent: tuple, name: str):
    """Draws a colored circle with initials when image fails to load."""
    r = size // 2
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=accent)
    initials = "".join([p[0].upper() for p in name.split() if p])[:3]
    font     = get_font(max(size // 4, 20))
    bbox     = draw.textbbox((0, 0), initials, font=font)
    tw, th   = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text((cx - tw // 2, cy - th // 2), initials,
              font=font, fill=(255, 255, 255))


def draw_bottom_banner(img: Image.Image, accent: tuple, text: str,
                        font, height: int = 65) -> Image.Image:
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, img.height - height, img.width, img.height], fill=accent)
    centered_text(draw, text, img.height - height + 20, font, (255, 255, 255), img.width)
    return img


# ── Poster 1: Anime Character Birthday ─────────────────────────────────────────

async def generate_character_poster(person: dict) -> str | None:
    try:
        name        = person.get("name", "Unknown")
        image_url   = person.get("image_url", "")
        series      = person.get("series", "")
        birth_month = person.get("birth_month", datetime.now().month)
        birth_day   = person.get("birth_day", datetime.now().day)
        birth_year  = person.get("birth_year")

        bg, accent = get_theme(series, SERIES_COLORS)

        img  = Image.new("RGB", (W, 750), bg)
        draw_gradient(img, bg, accent)
        draw = ImageDraw.Draw(img)

        f_banner = get_font(36)
        f_name   = get_font(50)
        f_series = get_font(26)
        f_date   = get_font(28)
        f_small  = get_font(20)

        # Top banner
        draw.rectangle([0, 0, W, 85], fill=accent)
        centered_text(draw, "🎂  HAPPY BIRTHDAY!  🎂", 22, f_banner, (255, 255, 255), W)

        # Image placement
        img_size = 300
        paste_y  = 100
        paste_x  = (W - img_size) // 2

        # ✅ FIXED IMAGE LOGIC
        char_img = await download_image(image_url)

        if char_img:
            circle = circle_crop(char_img, img_size)
            img = paste_circle_with_ring(img, circle, paste_x, paste_y, img_size, accent)
            draw = ImageDraw.Draw(img)
        else:
            print(f"⚠️ Image failed for {name} - using fallback circle")

            cx = W // 2
            cy = paste_y + img_size // 2

            # Draw colored circle background
            draw.ellipse(
                [cx - img_size//2, cy - img_size//2,
                 cx + img_size//2, cy + img_size//2],
                fill=accent
            )

            # Add character initials in the circle
            initials = "".join([part[0].upper() for part in name.split() if part])
            if not initials:
                initials = name[0].upper() if name else "?"

            f_initials = get_font(80)
            bbox = draw.textbbox((0, 0), initials, font=f_initials)
            text_width = bbox[2] - bbox[0]
            text_height = bbox[3] - bbox[1]
            text_x = cx - text_width // 2
            text_y = cy - text_height // 2
            draw.text((text_x, text_y), initials, font=f_initials, fill=(255, 255, 255))

        # Name
        name_y = 425
        centered_text(draw, name, name_y, f_name, (255, 255, 255), W)

        # Accent line
        lw = min(len(name) * 14, 380)
        draw.rectangle([(W - lw) // 2, name_y + 60, (W + lw) // 2, name_y + 64], fill=accent)

        # Series
        if series:
            centered_text(draw, series.upper(), name_y + 74, f_series, accent, W)

        # Date
        month_name = MONTHS[birth_month] if birth_month else ""
        date_text  = f"{month_name} {birth_day}"
        if birth_year:
            date_text += f", {birth_year}"

        centered_text(draw, date_text, name_y + 110, f_date, (220, 220, 220), W)

        img = draw_bottom_banner(img, accent, "✨  Anime & Entertainment News  ✨", f_small)

        fname = f"{POSTER_DIR}/char_{safe_name(name)}_{birth_month}_{birth_day}.png"
        img.save(fname, "PNG")

        print(f"🎨 Character poster saved: {fname}")
        return fname

    except Exception as e:
        print(f"❌ Character poster error: {e}")
        import traceback; traceback.print_exc()
        return None


# ── Poster 2: VA Birthday with Character Grid ──────────────────────────────────

async def generate_va_poster(person: dict) -> str | None:
    try:
        name        = person.get("name", "Unknown")
        image_url   = person.get("image_url", "")
        known_for   = person.get("known_for", [])
        grid_images = person.get("grid_images", [])
        birth_month = person.get("birth_month", datetime.now().month)
        birth_day   = person.get("birth_day", datetime.now().day)
        birth_year  = person.get("birth_year")
        occupations = person.get("occupations", ["Voice Actor"])

        bg     = (15, 15, 25)
        accent = (255, 200, 50)

        img  = Image.new("RGB", (W, H), bg)
        draw_gradient(img, bg, accent, intensity=0.15)
        draw = ImageDraw.Draw(img)

        f_banner = get_font(34)
        f_name   = get_font(46)
        f_occ    = get_font(22)
        f_date   = get_font(26)
        f_char   = get_font(16)
        f_series = get_font(13)
        f_small  = get_font(18)

        # Top banner
        draw.rectangle([0, 0, W, 80], fill=accent)
        centered_text(draw, "🎂  HAPPY BIRTHDAY!  🎂", 18, f_banner, (15, 15, 25), W)

        # VA photo
        va_size = 220
        paste_y = 95
        paste_x = (W - va_size) // 2

        va_img = await download_image(image_url)

        if va_img:
            circle = circle_crop(va_img, va_size)
            img = paste_circle_with_ring(img, circle, paste_x, paste_y, va_size, accent)
            draw = ImageDraw.Draw(img)
        else:
            print(f"⚠️ VA image failed for {name}")

            cx = paste_x + va_size // 2
            cy = paste_y + va_size // 2

            draw.ellipse(
                [cx - va_size//2, cy - va_size//2,
                cx + va_size//2, cy + va_size//2],
                fill=(40, 40, 60)
            )

            draw_placeholder_circle(draw, cx, cy, va_size, accent, name)

        # VA name
        name_y = paste_y + va_size + 18
        centered_text(draw, name, name_y, f_name, (255, 255, 255), W)

        # Occupation
        occ = occupations[0] if occupations else "Voice Actor"
        centered_text(draw, occ.upper(), name_y + 55, f_occ, accent, W)

        # Date
        month_name = MONTHS[birth_month] if birth_month else ""
        date_text  = f"{month_name.upper()} {birth_day}"
        if birth_year:
            date_text += f"  •  {birth_year}"
        centered_text(draw, date_text, name_y + 82, f_date, (200, 200, 200), W)

        # Divider
        div_y = name_y + 118
        draw.rectangle([40, div_y, W - 40, div_y + 2], fill=accent)

        # Character grid — 3 cols x 2 rows
        cols      = 3
        cell_w    = 200
        cell_h    = 220
        padding_x = (W - cols * cell_w) // (cols + 1)
        grid_y    = div_y + 15

        for i in range(6):
            col    = i % cols
            row    = i // cols
            cell_x = padding_x + col * (cell_w + padding_x)
            cell_y = grid_y + row * (cell_h + 10)

            img_url  = grid_images[i] if i < len(grid_images) else None
            char_img = None

            if img_url and isinstance(img_url, str) and img_url.startswith("http"):
                char_img = await download_image(img_url, size=(cell_w, 165))

            draw.rectangle([cell_x, cell_y, cell_x + cell_w, cell_y + 165],
                           fill=(30, 30, 45), outline=accent, width=1)

            if char_img:
                img.paste(char_img.convert("RGB"), (cell_x, cell_y))
            else:
                # Placeholder with character initial or "?"
                char_initial = "?"
                if i < len(known_for):
                    parts = known_for[i].split(" - ", 1)
                    char_initial = parts[0][0].upper() if parts[0] else "?"
                cx = cell_x + cell_w // 2
                cy = cell_y + 82
                draw.text((cx - 8, cy - 20), char_initial,
                          font=get_font(40), fill=accent)

            # Character name and series labels
            char_label   = ""
            series_label = ""
            if i < len(known_for):
                parts        = known_for[i].split(" - ", 1)
                char_label   = parts[0][:22]
                series_label = parts[1][:24] if len(parts) > 1 else ""

            draw.text((cell_x + 4, cell_y + 168), char_label,
                      font=f_char, fill=(255, 255, 255))
            draw.text((cell_x + 4, cell_y + 188), series_label,
                      font=f_series, fill=accent)

        img = draw_bottom_banner(img, accent, "✨  Anime & Entertainment News  ✨", f_small)

        fname = f"{POSTER_DIR}/va_{safe_name(name)}_{birth_month}_{birth_day}.png"
        img.save(fname, "PNG")
        print(f"🎨 VA poster saved: {fname}")
        return fname

    except Exception as e:
        print(f"❌ VA poster error: {e}")
        import traceback; traceback.print_exc()
        return None


# ── Poster 3: Hollywood Actor Birthday ─────────────────────────────────────────

async def generate_actor_poster(person: dict) -> str | None:
    try:
        name          = person.get("name", "Unknown")
        nickname      = person.get("nickname", "")
        image_url     = person.get("image_url", "")
        known_for     = person.get("known_for", [])
        birth_month   = person.get("birth_month", datetime.now().month)
        birth_day     = person.get("birth_day", datetime.now().day)
        birth_year    = person.get("birth_year")
        movie_posters = person.get("grid_images", [])

        bg     = (10, 10, 25)
        accent = (220, 180, 30)

        img  = Image.new("RGB", (W, H), bg)
        draw_gradient(img, bg, accent)
        draw = ImageDraw.Draw(img)

        f_banner = get_font(34)
        f_name   = get_font(48)
        f_nick   = get_font(24)
        f_date   = get_font(26)
        f_small  = get_font(18)
        f_mov    = get_font(16)

        # Top banner
        draw.rectangle([0, 0, W, 80], fill=accent)
        centered_text(draw, "🎂  HAPPY BIRTHDAY!  🎂", 18, f_banner, (10, 10, 25), W)

        # Actor photo
        va_size = 240
        paste_y = 90
        paste_x = (W - va_size) // 2

        actor_img = await download_image(image_url)
        if actor_img:
            circle = circle_crop(actor_img, va_size)
            img    = paste_circle_with_ring(img, circle, paste_x, paste_y, va_size, accent)
            draw   = ImageDraw.Draw(img)
        else:
            draw.ellipse([paste_x - 8, paste_y - 8,
                          paste_x + va_size + 8, paste_y + va_size + 8],
                         outline=accent, width=5)
            draw_placeholder_circle(draw, paste_x + va_size // 2,
                                    paste_y + va_size // 2, va_size, accent, name)

        # Name + nickname
        name_y = paste_y + va_size + 15
        centered_text(draw, name, name_y, f_name, (255, 255, 255), W)
        if nickname:
            centered_text(draw, f"[ {nickname} ]", name_y + 56, f_nick, accent, W)

        # Date
        month_name = MONTHS[birth_month] if birth_month else ""
        date_text  = f"{month_name} {birth_day}"
        if birth_year:
            age        = datetime.now().year - birth_year
            date_text += f", {birth_year}  •  Turning {age} 🎉"
        centered_text(draw, date_text, name_y + 90, f_date, (200, 200, 200), W)

        if known_for:
            kf = " • ".join(known_for[:3])
            centered_text(draw, kf, name_y + 125, f_mov, (170, 170, 170), W)

        # Divider
        div_y = name_y + 155
        draw.rectangle([40, div_y, W - 40, div_y + 2], fill=accent)

        # Movie poster grid
        cols      = 3
        cell_w    = 190
        cell_h    = 280
        padding_x = (W - cols * cell_w) // (cols + 1)
        grid_y    = div_y + 15

        for i in range(6):
            col    = i % cols
            row    = i // cols
            cell_x = padding_x + col * (cell_w + padding_x)
            cell_y = grid_y + row * (cell_h + 10)

            url    = movie_posters[i] if i < len(movie_posters) else None
            poster = await download_image(url, size=(cell_w, cell_h))

            draw.rectangle([cell_x, cell_y, cell_x + cell_w, cell_y + cell_h],
                           fill=(30, 30, 45), outline=accent, width=1)
            if poster:
                img.paste(poster.convert("RGB"), (cell_x, cell_y))

        img = draw_bottom_banner(img, accent, "🎬  Entertainment News  🎬", f_small)

        fname = f"{POSTER_DIR}/actor_{safe_name(name)}_{birth_month}_{birth_day}.png"
        img.save(fname, "PNG")
        print(f"🎨 Actor poster saved: {fname}")
        return fname

    except Exception as e:
        print(f"❌ Actor poster error: {e}")
        import traceback; traceback.print_exc()
        return None


# ── Poster 4: On This Day ───────────────────────────────────────────────────────

async def generate_on_this_day_poster(event: dict) -> str | None:
    try:
        title       = event.get("title", "")
        description = event.get("description", "")
        year        = event.get("year", 2000)
        month       = event.get("month", datetime.now().month)
        day         = event.get("day", datetime.now().day)
        category    = event.get("category", "default")

        bg, accent = get_theme(category, CATEGORY_COLORS)

        img  = Image.new("RGB", (W, 720), bg)
        draw_gradient(img, bg, accent)
        draw = ImageDraw.Draw(img)

        f_top   = get_font(30)
        f_year  = get_font(86)
        f_title = get_font(36)
        f_desc  = get_font(22)
        f_date  = get_font(24)
        f_small = get_font(18)
        f_badge = get_font(20)

        # Top banner
        draw.rectangle([0, 0, W, 80], fill=accent)
        centered_text(draw, "📅  ON THIS DAY  📅", 20, f_top, (255, 255, 255), W)

        # Years ago text
        diff = datetime.now().year - year
        year_text = str(year) if diff == 0 else ("1 YEAR AGO" if diff == 1 else f"{diff} YEARS AGO")
        centered_text(draw, year_text, 95, f_year, accent, W)

        # Divider
        draw.rectangle([60, 210, W - 60, 214], fill=accent)

        # Date
        centered_text(draw, f"{MONTHS[month]} {day}, {year}", 224, f_date, (190, 190, 190), W)

        # Title
        title_lines = wrap_text(title, 34)
        ty = 268
        for line in title_lines[:2]:
            centered_text(draw, line, ty, f_title, (255, 255, 255), W)
            ty += 50

        # Description
        desc_lines = wrap_text(description, 54)
        dy = ty + 18
        for line in desc_lines[:4]:
            centered_text(draw, line, dy, f_desc, (185, 185, 185), W)
            dy += 34

        # Category badge
        badge = f"  {category.upper()}  "
        bx    = 50
        bbox  = draw.textbbox((bx, 642), badge, font=f_badge)
        draw.rectangle([bbox[0]-8, bbox[1]-4, bbox[2]+8, bbox[3]+4], fill=accent)
        draw.text((bx, 642), badge, font=f_badge, fill=(10, 10, 30))

        img = draw_bottom_banner(img, accent, "✨  Anime & Entertainment News  ✨",
                                  f_small, height=60)

        fname = f"{POSTER_DIR}/otd_{safe_name(title[:30])}_{month}_{day}.png"
        img.save(fname, "PNG")
        print(f"🎨 On-This-Day poster saved: {fname}")
        return fname

    except Exception as e:
        print(f"❌ On This Day poster error: {e}")
        import traceback; traceback.print_exc()
        return None


# ── Router ─────────────────────────────────────────────────────────────────────

async def generate_birthday_poster(person: dict) -> str | None:
    person_type = person.get("type", "character")
    if person_type == "character":
        return await generate_character_poster(person)
    elif person_type == "staff":
        return await generate_va_poster(person)
    elif person_type == "actor":
        return await generate_actor_poster(person)
    return await generate_character_poster(person)