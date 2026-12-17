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

BRAND_LINE_1 = "ЧЕСТНО"
BRAND_LINE_2 = "НОВОСТИ"
BG_TOP = (29, 62, 114)      # #1D3E72
BG_MID = (20, 48, 94)       # #14305E
BG_BOTTOM = (14, 36, 72)    # #0E2448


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
    """Акцентная схема категории: (фон, акцент). Фон у всех карточек — фирменный синий."""
    key = (category or "общество").lower()
    bg, accent = config.CARD_THEMES.get(
        key, config.CARD_THEMES.get("общество", (config.CARD_BG, config.CARD_ACCENT))
    )
    return bg, accent


def _rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def _mix(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(int(round(a + (b - a) * t)) for a, b in zip(c1, c2))


def make_background(width: int, height: int) -> Image.Image:
    """Фирменный фон в стиле логотипа: глубокий синий градиент, диагональная
    фактура и лёгкая виньетка по краям."""
    grad = Image.new("RGB", (width, height))
    d = ImageDraw.Draw(grad)
    for y in range(height):
        t = y / max(height - 1, 1)
        color = _mix(BG_TOP, BG_MID, t / 0.55) if t < 0.55 else _mix(BG_MID, BG_BOTTOM,
                                                                   (t - 0.55) / 0.45)
        d.line((0, y, width, y), fill=color)

    # Мягкие диагональные полосы (как фактура на логотипе)
    texture = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    td = ImageDraw.Draw(texture)
    for offset, alpha, band in (
        (-int(width * 0.15), 10, 150), (int(width * 0.22), 7, 220),
        (int(width * 0.55), 9, 120), (int(width * 0.8), 6, 180),
    ):
        td.polygon(
            [(offset, height), (offset + band, height),
             (offset + int(height * 0.55) + band, 0), (offset + int(height * 0.55), 0)],
            fill=(255, 255, 255, alpha),
        )
    # Точечный шум для «фотографической» глубины
    noise = Image.effect_noise((width, height), 14).convert("L")
    noise_mask = noise.point(lambda v: int(abs(v - 128) * 0.10))
    grad.paste(Image.new("RGB", (width, height), (255, 255, 255)), (0, 0), noise_mask)
    grad = Image.alpha_composite(grad.convert("RGBA"), texture).convert("RGB")

    # Виньетка
    radial = Image.radial_gradient("L").resize((width, height))
    vignette_mask = radial.point(lambda v: int(v * 0.38))
    grad = Image.composite(Image.new("RGB", (width, height), BG_BOTTOM), grad, vignette_mask)
    return grad


def _tracked_width(d: ImageDraw.ImageDraw, text: str, font, tracking: int) -> float:
    if not text:
        return 0.0
    return sum(d.textlength(ch, font=font) for ch in text) + tracking * (len(text) - 1)


def draw_tracked_centered(d: ImageDraw.ImageDraw, cx: int, y: int, text: str,
                          font, fill, tracking: int = 0) -> None:
    """Текст по центру с разрядкой (как в логотипе ЧЕСТНО / НОВОСТИ)."""
    total = _tracked_width(d, text, font, tracking)
    x = cx - total / 2
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + tracking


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
    """Лёгкий акцентный элемент под категорию, не ломающий фирменный стиль."""
    w, h = config.CARD_W, config.CARD_H
    cat = (category or "общество").lower()
    if cat in ("происшествия", "спорт"):
        d.polygon([(w - 120, 0), (w, 0), (w, 120)], fill=accent_rgb)
    elif cat in ("экономика", "технологии"):
        d.rectangle((0, 0, w, 6), fill=accent_rgb)
    elif cat == "политика":
        d.rectangle((0, h - 6, w, h), fill=accent_rgb)
    else:
        d.rectangle((0, h - 6, 240, h), fill=accent_rgb)


def make_card(title: str, category: str, source: str) -> str:
    font_path = ensure_font()
    _, accent = card_theme(category)
    accent_rgb = _rgb(accent)
    w, h = config.CARD_W, config.CARD_H
    img = make_background(w, h)
    d = ImageDraw.Draw(img)
    _draw_template(d, accent_rgb, category)
    m = 80
    cx = w // 2
    white = (255, 255, 255)
    soft_white = (225, 232, 244)

    # Фирменный блок-логотип: ЧЕСТНО / линия / НОВОСТИ
    brand_font = ImageFont.truetype(font_path, 34)
    draw_tracked_centered(d, cx, 24, BRAND_LINE_1, brand_font, white, tracking=5)
    d.line((cx - 165, 72, cx + 165, 72), fill=white, width=2)
    draw_tracked_centered(d, cx, 80, BRAND_LINE_2, brand_font, white, tracking=5)

    # Категория
    cat_font = ImageFont.truetype(font_path, 22)
    cat_text = (category or "общество").upper()
    draw_tracked_centered(d, cx, 136, cat_text, cat_font, accent_rgb, tracking=3)

    d.line((m, 174, w - m, 174), fill=soft_white, width=2)

    title = title or "Без заголовка"
    max_w = w - 2 * m
    area_top, area_height = 196, 392
    max_lines = 6
    lines: list[str] = []
    size = 60
    for size in range(60, 29, -4):
        head_font = ImageFont.truetype(font_path, size)
        lines = wrap_words(title, max_w, lambda s: d.textlength(s, font=head_font))
        line_h = int(size * 1.24)
        if len(lines) <= max_lines and len(lines) * line_h <= area_height:
            break
    line_h = int(size * 1.24)
    max_fit = max(area_height // max(line_h, 1), 1)
    if len(lines) > max_fit:
        lines = lines[:max_fit]
        lines[-1] = lines[-1].rstrip(" .,;:—") + "."

    y = area_top + max((area_height - len(lines) * line_h) // 2, 0)
    for line in lines:
        line_w = d.textlength(line, font=head_font)
        d.text(((w - line_w) / 2, y), line, font=head_font, fill=white)
        y += line_h

    d.line((m, 612, w - m, 612), fill=soft_white, width=2)
    stamp = datetime.now(config.MSK).strftime("%d.%m.%Y %H:%M")
    foot_font = ImageFont.truetype(font_path, 24)
    footer = f"Источник: {source} · {stamp} МСК"
    foot_w = d.textlength(footer, font=foot_font)
    d.text(((w - foot_w) / 2, 630), footer, font=foot_font, fill=soft_white)

    _add_watermark(img, font_path)

    os.makedirs(config.CARDS_DIR, exist_ok=True)
    name = hashlib.md5(f"{title}{source}".encode()).hexdigest()[:12]
    path = os.path.join(config.CARDS_DIR, f"card_{name}.png")
    img.save(path)
    return path
