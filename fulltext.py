import logging

import requests
import trafilatura

from config import FULLTEXT_MIN_CHARS
from summarize import strip_dateline

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
}


def fetch_full_text(url: str, timeout: int = 15) -> str | None:
    """Скачивает страницу и извлекает текст статьи. None при неудаче."""
    try:
        resp = requests.get(url, timeout=timeout, headers=HEADERS)
        resp.raise_for_status()
        # Если кодировка не указана в заголовках, requests подставляет ISO-8859-1 —
        # в этом случае определяем кодировку по содержимому (корректная кириллица).
        encoding = getattr(resp, "encoding", None)
        if not encoding or encoding.lower() == "iso-8859-1":
            resp.encoding = resp.apparent_encoding
        text = trafilatura.extract(
            resp.text,
            include_comments=False,
            include_tables=False,
            favor_precision=True,
        )
        if text and len(text.strip()) >= FULLTEXT_MIN_CHARS:
            return strip_dateline(text.strip())
        logger.info("Полный текст пустой/короткий: %s", url)
        return None
    except Exception as e:
        logger.warning("Полный текст не получен (%s): %s", url, e)
        return None
