import calendar
import html
import logging
import re
from difflib import SequenceMatcher

import feedparser

logger = logging.getLogger(__name__)

CATEGORIES = {
    "политика": ["президент", "кремль", "министр", "госдум", "законопроект",
                 "выбор", "песков", "лавров", "совфед"],
    "экономика": ["рубл", "инфляц", "бюджет", "налог", "курс", "цен",
                  "банк", "экспорт", "импорт", "нефт", "газ"],
    "спорт": ["футбол", "хоккей", "олимпиад", "чемпион", "матч", "турнир", "спортсмен"],
    "технологии": ["искусственн", "космос", "гаджет", "стартап", "нейросет",
                   "спутник", "ракет", "робот"],
    "происшествия": ["пожар", "дтп", "авари", "задержа", "взрыв", "наводнен", "землетрясен"],
}

CATEGORY_EMOJI = {
    "политика": "🏛", "экономика": "💰", "спорт": "🏅",
    "технологии": "🚀", "происшествия": "🚨", "общество": "👥",
}
DEFAULT_CATEGORY = "общество"


def clean_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def categorize(title: str, description: str = "") -> str:
    text = f"{title} {description}".lower()
    for category, keywords in CATEGORIES.items():
        if any(k in text for k in keywords):
            return category
    return DEFAULT_CATEGORY


def extract_image(entry) -> str | None:
    thumbs = entry.get("media_thumbnail") or []
    if thumbs:
        return thumbs[0].get("url")
    for media in entry.get("media_content") or []:
        if media.get("url") and str(media.get("type", "")).startswith("image"):
            return media["url"]
    for enc in entry.get("enclosures") or []:
        if str(enc.get("type", "")).startswith("image"):
            return enc.get("href") or enc.get("url")
    for link in entry.get("links") or []:
        if link.get("rel") == "enclosure" and str(link.get("type", "")).startswith("image"):
            return link.get("href")
    content = entry.get("summary", "")
    if not content and entry.get("content"):
        content = entry["content"][0].get("value", "")
    match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', content or "")
    return match.group(1) if match else None


def is_duplicate(item: dict, history_items: list, threshold: float = 0.85,
                 check_last: int = 100) -> bool:
    link = item["link"]
    title = item["title"].lower()
    for old in history_items:
        if old.get("link") == link:
            return True
    for old in history_items[-check_last:]:
        if SequenceMatcher(None, title, old.get("title", "").lower()).ratio() >= threshold:
            return True
    return False


def is_quiet_time(hour: int, start: int, end: int) -> bool:
    if start == end:
        return False
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end


def entry_timestamp(entry) -> float:
    for field in ("published_parsed", "updated_parsed"):
        value = entry.get(field)
        if value:
            try:
                return float(calendar.timegm(value))
            except (TypeError, ValueError, OverflowError):
                continue
    return 0.0


def fetch_news(feeds: list, per_feed: int = 15) -> tuple[list[dict], dict]:
    """Возвращает (новости, статистика лент). Новости отсортированы: свежие вперёд."""
    items, stats = [], {}
    for feed_info in feeds:
        url, source = feed_info["url"], feed_info["source"]
        ok, count = False, 0
        try:
            parsed = feedparser.parse(url)
            count = len(parsed.entries)
            ok = count > 0
            for entry in parsed.entries[:per_feed]:
                link = entry.get("link")
                title = clean_html(entry.get("title", ""))
                if not link or not title:
                    continue
                raw_desc = entry.get("summary", entry.get("description", ""))
                items.append({
                    "source": source,
                    "title": title,
                    "description": clean_html(raw_desc)[:500],
                    "link": link,
                    "image": extract_image(entry),
                    "category": categorize(title, raw_desc),
                    "published": entry_timestamp(entry),
                })
        except Exception as e:
            logger.error("Ошибка парсинга %s: %s", url, e)
        stats[url] = {"ok": ok, "count": count, "source": source}
    items.sort(key=lambda x: x.get("published", 0.0), reverse=True)
    return items, stats
