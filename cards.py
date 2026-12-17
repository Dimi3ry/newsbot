import hashlib
import logging
import os
from datetime import datetime

import requests
from PIL import Image, ImageDraw, ImageFont

import config

logger = logging.getLogger(__name__)

SYSTEM_FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "C:/Windows/Fonts/georgiab.ttf",
    "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
]


def ensure_font() -> str:
    local = os.path.join(config.FONTS_DIR, "PTSerif-Web-Bold.ttf")
    if os.path.exists(local):
        return local
    try:
        resp = requests.get(config.FONT_URL, timeout=30)
        resp.raise_for_status()
        os.makedirs(config.FONTS_DIR, exist_ok=True)
        with open(local, "wb") as f:
            f.write(resp.content)
        return local
    except Exception as e:
        logger.warning("Не удалось скачать шрифт (%s), ищу системный", e)
    for path in SYSTEM_FONTS:
        if os.path.exists(path):
            return path
    raise RuntimeError("Нет шрифта с кириллицей для карточки")


def wrap_words(text, max_width, measure):
    lines, current = [], ""
    for word in text.split():
        if measure(word) > max_width:
            # Слишком длинное слово (URL, хештег) — режем по символам, чтобы не вылезло за карточку
            if current:
                lines.append(current)
                current = ""
            chunk = ""
            for ch in word:
                if chunk and measure(chunk + ch) > max_width:
                    lines.append(chunk)
                    chunk = ch
                else:
                    chunk += ch
            current = chunk
            continue
        trial = f"{current} {word}".strip()
        if not current or measure(trial) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def make_card(title: str, category: str, source: str) -> str:
    font_path = ensure_font()
    img = Image.new("RGB", (config.CARD_W, config.CARD_H), config.CARD_BG)
    d = ImageDraw.Draw(img)
    m = 80

    brand_font = ImageFont.truetype(font_path, 40)
    cat_font = ImageFont.truetype(font_path, 30)
    foot_font = ImageFont.truetype(font_path, 28)

    d.text((m, 62), config.BRAND_NAME, font=brand_font, fill=config.CARD_FG)
    cat = (category or "общество").upper()
    cat_w = d.textlength(cat, font=cat_font)
    cat_x = config.CARD_W - m - cat_w
    d.ellipse((cat_x - 34, 74, cat_x - 18, 90), fill=config.CARD_ACCENT)
    d.text((cat_x, 66), cat, font=cat_font, fill=config.CARD_FG)
    d.line((m, 150, config.CARD_W - m, 150), fill=config.CARD_FG, width=3)

    title = title or "Без заголовка"
    max_w = config.CARD_W - 2 * m
    max_lines = 6
    for size in range(68, 35, -4):
        head_font = ImageFont.truetype(font_path, size)
        lines = wrap_words(title, max_w, lambda s: d.textlength(s, font=head_font))
        if len(lines) <= max_lines:
            break
    if len(lines) > max_lines:
        # Без многоточий: обрезаем по границе строки и ставим точку.
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(" .,;:—") + "."

    y = 210
    for line in lines:
        d.text((m, y), line, font=head_font, fill=config.CARD_FG)
        y += int(size * 1.2)

    d.line((m, 620, config.CARD_W - m, 620), fill=config.CARD_FG, width=2)
    stamp = datetime.now(config.MSK).strftime("%d.%m.%Y %H:%M")
    d.text((m, 645), f"Источник: {source} · {stamp} МСК", font=foot_font, fill=config.CARD_FG)

    os.makedirs(config.CARDS_DIR, exist_ok=True)
    name = hashlib.md5(f"{title}{source}".encode()).hexdigest()[:12]
    path = os.path.join(config.CARDS_DIR, f"card_{name}.png")
    img.save(path)
    return path
