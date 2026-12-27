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


def can_retry(record: dict, platform: str, max_attempts: int, max_age_hours: float) -> bool:
    """Стоит ли ещё раз публиковать старую новость на платформу."""
    posted_at = _parse_iso(record.get("posted_at"))
    if posted_at:
        age = (datetime.now(timezone.utc) - posted_at).total_seconds()
        if age > max_age_hours * 3600:
            return False
    return record.get("attempts", {}).get(platform, 0) < max_attempts


def _parse_iso(value) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None


def update_no_post_alert(history: dict, now: datetime, threshold_hours: float) -> bool:
    """Проверяет, не было ли публикаций дольше threshold_hours.

    Возвращает True, если пора отправить алерт владельцу. Повторяет алерт
    не чаще раза в threshold_hours, пока публикаций нет; после новой
    публикации отсчёт начинается заново.
    """
    if not threshold_hours or threshold_hours <= 0:
        return False
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    state = history.setdefault("no_post_alert", {})
    tracking_since = _parse_iso(state.get("tracking_since"))
    if tracking_since is None:
        state["tracking_since"] = now.isoformat()
        tracking_since = now

    last_post = tracking_since
    for rec in reversed(history.get("items", [])):
        posted_at = _parse_iso(rec.get("posted_at"))
        if posted_at:
            last_post = posted_at
            break

    if (now - last_post).total_seconds() < threshold_hours * 3600:
        return False
    last_alert = _parse_iso(state.get("last_alert_at"))
    if last_alert and (now - last_alert).total_seconds() < threshold_hours * 3600:
        return False
    state["last_alert_at"] = now.isoformat()
    return True


def count_posts_since(history: dict, since: datetime) -> int:
    """Сколько публикаций было после указанного момента (для алертов/дайджеста)."""
    if since.tzinfo is None:
        since = since.replace(tzinfo=timezone.utc)
    count = 0
    for rec in history.get("items", []):
        posted_at = _parse_iso(rec.get("posted_at"))
        if posted_at and posted_at >= since:
            count += 1
    return count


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
