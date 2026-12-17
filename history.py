import json
import logging
import os
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


def load_history(path: str) -> dict:
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("items"), list):
                return data
        except (json.JSONDecodeError, OSError) as e:
            logger.warning("История повреждена (%s), начинаем заново", e)
    return {"items": []}


def save_history(history: dict, path: str) -> None:
    """Атомарная запись: сначала во временный файл, потом замена."""
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def add_item(history: dict, item: dict, limit: int = 500,
             published_to: list | None = None) -> dict:
    record = {k: item[k] for k in ("source", "title", "link", "category") if k in item}
    record["posted_at"] = datetime.now(timezone.utc).isoformat()
    if published_to is not None:
        record["published_to"] = list(published_to)
    history["items"].append(record)
    if len(history["items"]) > limit:
        history["items"] = history["items"][-limit:]
    return record


def update_feed_health(history: dict, stats: dict, threshold: int) -> tuple[list, list]:
    """Счётчики молчания лент. Возвращает (сломались_сейчас, восстановились)."""
    health = history.setdefault("feed_health", {})
    broken, recovered = [], []
    for url, st in stats.items():
        rec = health.setdefault(url, {"fail_count": 0})
        if st.get("ok"):
            if rec.get("fail_count", 0) >= threshold:
                recovered.append(url)
            rec["fail_count"] = 0
            rec["last_ok"] = datetime.now(timezone.utc).isoformat()
        else:
            rec["fail_count"] = rec.get("fail_count", 0) + 1
            if rec["fail_count"] == threshold:
                broken.append(url)
    return broken, recovered
