import argparse
import logging
import sys
import time
import traceback
from datetime import datetime

import config
from alerts import notify_owner
from cards import make_card
from fulltext import fetch_full_text
from history import (
    add_item, load_history, save_history, update_feed_health, update_no_post_alert,
)
from news import (
    fetch_news, find_duplicate, is_quiet_time, is_russia_related, rank_items,
)
from publishers import TelegramPublisher, VKPublisher, post_budget, publish_to_all
from summarize import summarize

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("bot")


def init_publishers() -> list:
    publishers = []
    if config.BOT_TOKEN and config.CHANNEL_ID:
        publishers.append(TelegramPublisher(config.BOT_TOKEN, config.CHANNEL_ID))
    if config.VK_ACCESS_TOKEN and config.VK_GROUP_ID:
        publishers.append(VKPublisher(config.VK_ACCESS_TOKEN, config.VK_GROUP_ID))
    return publishers


def run_news(publishers: list, force: bool = False) -> None:
    now = datetime.now(config.MSK)
    if is_quiet_time(now.hour, config.QUIET_START, config.QUIET_END) and not force:
        log.info("Тихий час (%s МСК) — публикации возобновятся в %02d:00",
                 now.strftime("%H:%M"), config.QUIET_END)
        return

    history = load_history(config.HISTORY_FILE)
    items, stats = fetch_news(config.RSS_FEEDS, per_feed=config.FETCH_PER_FEED,
                              timeout=config.FEED_TIMEOUT)
    broken, recovered = update_feed_health(history, stats, config.FEED_FAIL_THRESHOLD)
    # Важные новости вперёд, свежесть учитывается как убывающая добавка.
    items = rank_items(items, half_life_hours=config.IMPORTANCE_FRESHNESS_HOURS)
    posted, failures, skipped = 0, [], 0

    try:
        for item in items:
            match = find_duplicate(
                item, history["items"], config.FUZZY_THRESHOLD,
                event_threshold=config.EVENT_DEDUP_THRESHOLD,
            )
            targets = publishers
            if match is not None:
                done = match.get("published_to")
                if not isinstance(done, list):
                    # старые записи без разбивки по платформам считаем опубликованными везде
                    continue
                targets = [p for p in publishers if p.name not in done]
                if not targets:
                    continue

            # Фильтр: только новости про Россию
            if not is_russia_related(item["title"], item.get("description", "")):
                skipped += 1
                continue

            # Полный текст статьи
            if config.FULLTEXT_ENABLED:
                full = fetch_full_text(item["link"], timeout=config.FULLTEXT_TIMEOUT)
                if full:
                    item["full_text"] = full

            # Выжимка + проверка минимальной длины
            body = (item.get("full_text") or item.get("description") or "").strip()
            summary = summarize(body, post_budget(item), title=item["title"])
            if len(summary) < config.MIN_SUMMARY_CHARS:
                skipped += 1
                log.info("Пропуск: выжимка слишком короткая (%d символов) — %s",
                         len(summary), item["title"][:60])
                continue
            item["summary"] = summary

            # Нет фото из RSS → фирменная карточка
            if not item.get("image"):
                try:
                    item["image"] = make_card(item["title"], item["category"], item["source"])
                except Exception as e:
                    log.warning("Карточка не создана (%s) — пост без картинки", e)

            # Публикуем только на те платформы, где новости ещё нет:
            # так частичный сбой (например, VK лёг) дозаправляется в следующий запуск.
            results = publish_to_all(item, targets)
            succeeded = [name for name, ok in results.items() if ok]
            if succeeded:
                if match is not None:
                    done = match.get("published_to") or []
                    match["published_to"] = sorted(set(done) | set(succeeded))
                else:
                    add_item(history, item, config.MAX_HISTORY, published_to=succeeded)
                posted += 1
                log.info("Опубликовано [%s] %s (%s)",
                         item["category"], item["title"][:60], ", ".join(succeeded))
            failures += [f"{item['title'][:40]} -> {name}"
                         for name, ok in results.items() if not ok]

            if posted >= config.MAX_POSTS_PER_RUN:
                break
            time.sleep(config.POST_DELAY_SECONDS)
    finally:
        save_history(history, config.HISTORY_FILE)

    if posted == 0:
        log.info("Новых новостей нет — запуск без публикации (пропущено: %d)", skipped)
    else:
        log.info("Опубликовано: %d, пропущено: %d", posted, skipped)

    names = {f["url"]: f["source"] for f in config.RSS_FEEDS}
    if broken:
        notify_owner(f"Ленты молчат {config.FEED_FAIL_THRESHOLD} запусков подряд:\n"
                     + "\n".join(names.get(u, u) for u in broken))
    if recovered:
        notify_owner("Ленты восстановились:\n"
                     + "\n".join(names.get(u, u) for u in recovered))
    if failures:
        notify_owner("Ошибки публикации:\n" + "\n".join(failures[:10]))
    hours = getattr(config, "NO_POST_ALERT_HOURS", 0)
    if update_no_post_alert(history, now.astimezone(config.MSK), hours):
        notify_owner(
            f"Публикаций не было уже {hours:g} ч. Проверьте ленты, секреты и логи Actions."
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="игнорировать тихий час")
    args = parser.parse_args()

    try:
        publishers = init_publishers()
    except Exception:
        notify_owner("Не удалось инициализировать платформы:\n"
                     + traceback.format_exc(limit=3))
        raise
    if not publishers:
        notify_owner("Не настроена ни одна платформа! Проверьте секреты.")
        sys.exit(1)

    log.info("Платформы: %s", ", ".join(p.name for p in publishers))
    try:
        run_news(publishers, force=args.force)
    except Exception:
        notify_owner("Бот упал:\n" + traceback.format_exc(limit=3))
        raise


if __name__ == "__main__":
    main()
