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


def card_theme(category: str) -> tuple[str, str]:
    """Цветовая схема карточки под категорию: (фон, акцент)."""
    key = (category or "общество").lower()
    fallback = config.CARD_THEMES.get("общество", (config.CARD_BG, config.CARD_ACCENT))
    return config.CARD_THEMES.get(key, fallback)


def _rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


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


def _add_watermark(img: Image.Image, font_path: str) -> None:
    """Диагональный полупрозрачный водяной знак по центру карточки."""
    text = getattr(config, "CARD_WATERMARK", "") or ""
    if not text:
        return
    alpha = int(getattr(config, "CARD_WATERMARK_ALPHA", 34))
    wm_font = ImageFont.truetype(font_path, 96)
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    bbox = probe.textbbox((0, 0), text, font=wm_font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    layer = Image.new("RGBA", (tw + 40, th + 40), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((20 - bbox[0], 20 - bbox[1]), text,
                               font=wm_font, fill=(255, 255, 255, alpha))
    rotated = layer.rotate(18, expand=True, resample=Image.Resampling.BICUBIC)
    x = (img.width - rotated.width) // 2
    y = (img.height - rotated.height) // 2
    img.paste(rotated, (x, y), rotated)


def _draw_template(d: ImageDraw.ImageDraw, accent_rgb: tuple[int, int, int],
                   category: str) -> None:
    """Декоративные элементы шаблона (разные для разных категорий)."""
    w, h = config.CARD_W, config.CARD_H
    cat = (category or "общество").lower()
    # Верхняя акцентная полоса
    d.rectangle((0, 0, w, 14), fill=accent_rgb)
    if cat in ("происшествия", "спорт"):
        # Диагональный акцент в правом верхнем углу
        d.polygon([(w - 220, 0), (w, 0), (w, 140)], fill=accent_rgb)
    elif cat in ("экономика", "технологии"):
        # Вертикальная акцентная плашка слева
        d.rectangle((0, 0, 18, h), fill=accent_rgb)
    elif cat == "политика":
        # Двойная линия под шапкой
        d.rectangle((0, h - 14, w, h), fill=accent_rgb)
    else:
        # Точка-маркер в правом нижнем углу
        d.ellipse((w - 90, h - 90, w - 30, h - 30), fill=accent_rgb)


def make_card(title: str, category: str, source: str) -> str:
    font_path = ensure_font()
    bg, accent = card_theme(category)
    img = Image.new("RGB", (config.CARD_W, config.CARD_H), bg)
    d = ImageDraw.Draw(img)
    accent_rgb = _rgb(accent)
    _draw_template(d, accent_rgb, category)
    m = 80

    brand_font = ImageFont.truetype(font_path, 40)
    cat_font = ImageFont.truetype(font_path, 30)
    foot_font = ImageFont.truetype(font_path, 28)

    d.text((m, 62), config.BRAND_NAME, font=brand_font, fill=config.CARD_FG)
    cat = (category or "общество").upper()
    cat_w = d.textlength(cat, font=cat_font)
    cat_x = config.CARD_W - m - cat_w
    # Плашка категории в цвете акцента
    d.rounded_rectangle((cat_x - 22, 56, cat_x + cat_w + 22, 104), radius=12, fill=accent_rgb)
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

    _add_watermark(img, font_path)

    os.makedirs(config.CARDS_DIR, exist_ok=True)
    name = hashlib.md5(f"{title}{source}".encode()).hexdigest()[:12]
    path = os.path.join(config.CARDS_DIR, f"card_{name}.png")
    img.save(path)
    return path
