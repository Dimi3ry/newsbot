import logging

import requests

from config import BOT_TOKEN, OWNER_CHAT_ID

logger = logging.getLogger(__name__)


def notify_owner(text: str) -> None:
    if not BOT_TOKEN or not OWNER_CHAT_ID:
        logger.warning("OWNER_CHAT_ID не задан — алерт пропущен")
        return
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            json={"chat_id": OWNER_CHAT_ID, "text": f"🤖 ЧЕСТНО | НОВОСТИ\n{text}"},
            timeout=10,
        )
        if resp.status_code >= 400 or not resp.json().get("ok", False):
            logger.error("Telegram отклонил алерт (%s): %s", resp.status_code, resp.text[:200])
    except Exception as e:
        logger.error("Не удалось отправить алерт: %s", e)
