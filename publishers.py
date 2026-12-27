import hashlib
import io
import logging
import time

import requests
import telebot
import vk_api
from PIL import Image
from telebot.apihelper import ApiHTTPException, ApiTelegramException
from vk_api.exceptions import ApiError
from vk_api.upload import VkUpload

from config import (
    BRAND_NAME,
    IMAGE_DOWNLOAD_TIMEOUT,
    IMAGE_MAX_BYTES,
    IMAGE_MAX_SIDE,
    IMAGE_PROFILES,
    POST_TEXT_LIMIT,
    PUBLISH_RETRIES,
    RETRY_BASE_DELAY,
)
from news import CATEGORY_EMOJI
from summarize import summarize

logger = logging.getLogger(__name__)

# Отправили, но ответа нет: пост мог выйти, поэтому повторять нельзя.
UNKNOWN = "unknown"

IMAGE_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
}


class _NamedBytesIO(io.BytesIO):
    """BytesIO с именем файла: requests/VK используют его в multipart-запросе."""

    name = "image.jpg"


def is_transient_error(exc: Exception) -> bool:
    """Временная ли ошибка: лимит запросов, 5xx или сетевой сбой."""
    if isinstance(exc, ApiTelegramException):
        return exc.error_code == 429 or exc.error_code >= 500
    if isinstance(exc, ApiError):
        code = getattr(exc, "code", None)
        return code in (6, 10) or (isinstance(code, int) and code >= 500)
    return isinstance(exc, (requests.RequestException, ConnectionError, TimeoutError, OSError))


def _never_sent(exc: Exception) -> bool:
    """Соединение не установилось, значит запрос точно не дошёл."""
    if isinstance(exc, requests.ConnectTimeout):
        return True
    return isinstance(exc, requests.ConnectionError) and any(
        mark in str(exc) for mark in ("NewConnectionError", "NameResolutionError"))


def is_safe_to_resend(exc: Exception) -> bool:
    """Можно ли повторить отправку в Telegram без риска дубля."""
    if isinstance(exc, ApiTelegramException):
        return exc.error_code == 429
    return _never_sent(exc)


def is_ambiguous(exc: Exception) -> bool:
    """Неизвестно, принял ли Telegram сообщение."""
    if isinstance(exc, ApiTelegramException):
        return exc.error_code >= 500
    if isinstance(exc, ApiHTTPException):
        return getattr(exc.result, "status_code", 0) >= 500
    return (isinstance(exc, (requests.RequestException, ConnectionError, TimeoutError))
            and not _never_sent(exc))


def _retry_after(exc: Exception) -> float | None:
    """Сколько секунд просит подождать сервер (если указал)."""
    if isinstance(exc, ApiTelegramException):
        data = getattr(exc, "result_json", None) or {}
        params = (data.get("parameters") or {}) if isinstance(data, dict) else {}
        value = params.get("retry_after")
        if value is not None:
            try:
                return max(float(value), 0.0)
            except (TypeError, ValueError):
                return None
    if isinstance(exc, ApiError) and getattr(exc, "code", None) == 6:
        return 1.0
    return None


def call_with_retries(func, *args, attempts: int | None = None,
                      retry_if=is_transient_error, **kwargs):
    """Вызывает func с повторами при временных ошибках и экспоненциальной паузой."""
    total = max(int(attempts if attempts is not None else PUBLISH_RETRIES), 1)
    for attempt in range(total):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            if attempt >= total - 1 or not retry_if(e):
                raise
            delay = _retry_after(e)
            if delay is None:
                delay = RETRY_BASE_DELAY * (2 ** attempt)
            delay = min(delay, 60.0)
            logger.warning("Временная ошибка (%s), повтор %d/%d через %.1f с",
                           e, attempt + 2, total, delay)
            time.sleep(delay)
    raise RuntimeError("call_with_retries: unreachable")


def _read_image_bytes(source: str) -> bytes | None:
    try:
        if str(source).startswith(("http://", "https://")):
            resp = call_with_retries(
                lambda: requests.get(source, timeout=IMAGE_DOWNLOAD_TIMEOUT,
                                     headers=IMAGE_HEADERS),
                attempts=2,
            )
            resp.raise_for_status()
            data = resp.content
        else:
            with open(source, "rb") as f:
                data = f.read()
    except Exception as e:
        logger.warning("Картинка не скачалась (%s): %s", str(source)[:120], e)
        return None
    if not data or len(data) > IMAGE_MAX_BYTES:
        logger.warning("Картинка пустая или слишком большая (%d байт): %s",
                       len(data), str(source)[:120])
        return None
    return data


def _crop_to_aspect(img: Image.Image, aspect: tuple[int, int]) -> Image.Image:
    """Центрированный кроп под соотношение сторон (ширина, высота)."""
    aw, ah = aspect
    if not aw or not ah:
        return img
    target = aw / ah
    w, h = img.size
    current = w / h
    if abs(current - target) < 0.01:
        return img
    if current > target:
        new_w = max(int(round(h * target)), 1)
        left = (w - new_w) // 2
        return img.crop((left, 0, left + new_w, h))
    new_h = max(int(round(w / target)), 1)
    top = (h - new_h) // 2
    return img.crop((0, top, w, top + new_h))


def prepare_image(source: str, platform: str | None = None) -> tuple[bytes, str] | None:
    """Читает картинку и приводит к JPEG нужного размера/кропа под площадку."""
    data = _read_image_bytes(source)
    if not data:
        return None
    profile = IMAGE_PROFILES.get(platform, {}) if platform else {}
    max_side = int(profile.get("max_side", IMAGE_MAX_SIDE))
    aspect = profile.get("aspect")
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.seek(0)
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                rgba = img.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[-1])
                img = background
            else:
                img = img.convert("RGB")
            if aspect:
                img = _crop_to_aspect(img, tuple(aspect))
            img.thumbnail((max_side, max_side))
            out = io.BytesIO()
            img.save(out, format="JPEG", quality=88, optimize=True)
            return out.getvalue(), "image.jpg"
    except Exception as e:
        logger.warning("Картинка не распознана (%s): %s", str(source)[:120], e)
        return None


def build_header(category: str = "общество") -> str:
    """Шапка поста: бренд, эмодзи и хештег категории."""
    emoji = CATEGORY_EMOJI.get(category, "📰")
    return f"📰 {BRAND_NAME}\n{emoji} #{category}\n\n"


def build_footer(item: dict) -> str:
    source = (item.get("source") or "").strip()
    return f"\n\nИсточник: {source}" if source else ""


def post_budget(item: dict, limit: int = POST_TEXT_LIMIT) -> int:
    """Сколько символов остаётся под выжимку (без шапки, заголовка и отступов)."""
    header = build_header(item.get("category", "общество"))
    title = (item.get("title") or "").strip()
    return max(limit - len(header) - len(title) - len(build_footer(item)) - 2, 0)


def compose_post(item: dict, limit: int = POST_TEXT_LIMIT) -> str:
    """Шапка + заголовок + выжимка. Без ссылок и многоточий,
    выжимка из целых предложений, в конце источник. Гарантированно <= limit."""
    category = item.get("category", "общество")
    header = build_header(category)
    title = (item.get("title") or "").strip()

    # Если даже заголовок не влезает — аккуратно укорачиваем его.
    footer = build_footer(item)
    max_title = max(limit - len(header) - len(footer) - 2, 0)
    if len(title) > max_title:
        title = title[:max_title].rstrip(" ,;:—")

    # Готовая выжимка (сделана в bot.py) либо полный текст / описание.
    # Даже готовую выжимку при необходимости пересобираем по предложениям,
    # а не режем посреди слова.
    body = (item.get("summary")
            or item.get("full_text")
            or item.get("description")
            or "").strip()
    budget = max(limit - len(header) - len(title) - len(footer) - 2, 0)
    body = summarize(body, budget, title=title)

    post = header + title
    if body:
        post += "\n\n" + body
    return post + footer


class TelegramPublisher:
    name = "telegram"

    def __init__(self, token: str, channel_id: str):
        self.bot = telebot.TeleBot(token)
        self.channel_id = channel_id

    def _send(self, send, what: str) -> bool | str:
        """True — отправлено, False — точно нет, UNKNOWN — неизвестно."""
        try:
            call_with_retries(send, retry_if=is_safe_to_resend)
            return True
        except Exception as e:
            logger.warning("TG: %s не отправилось (%s)", what, e)
            return UNKNOWN if is_ambiguous(e) else False

    def _send_photo(self, image: str, text: str) -> bool | str:
        prepared = prepare_image(image, platform="telegram")
        if prepared:
            data, _filename = prepared
            result = self._send(lambda: self.bot.send_photo(
                self.channel_id, _NamedBytesIO(data), caption=text), "фото файлом")
            if result:
                return result
        # Запасной вариант — пусть Telegram сам сходит по URL.
        if str(image).startswith(("http://", "https://")):
            return self._send(lambda: self.bot.send_photo(
                self.channel_id, image, caption=text), "фото по URL")
        return False

    def publish(self, item: dict) -> bool | str:
        text = compose_post(item)
        # 1) Фото + текст в подписи = одно сообщение
        if item.get("image"):
            result = self._send_photo(item["image"], text)
            if result:  # True или UNKNOWN: второй раз не шлём
                return result
        # 2) Запасной вариант: одно текстовое сообщение
        return self._send(lambda: self.bot.send_message(
            self.channel_id, text, disable_web_page_preview=True), "сообщение")


class VKPublisher:
    name = "vk"

    def __init__(self, token: str, group_id: str):
        self.session = vk_api.VkApi(token=token)
        self.vk = self.session.get_api()
        self.upload = VkUpload(self.session)
        self.group_id = int(group_id)

    def _upload_image(self, image: str) -> str | None:
        prepared = prepare_image(image, platform="vk")
        if not prepared:
            return None
        data, _filename = prepared
        try:
            photo = call_with_retries(
                lambda: self.upload.photo_wall(
                    [_NamedBytesIO(data)], group_id=self.group_id
                )[0]
            )
            return f"photo{photo['owner_id']}_{photo['id']}"
        except Exception as e:
            logger.warning("VK: картинка не загрузилась (%s), пост без фото", e)
            return None

    def publish(self, item: dict) -> bool:
        try:
            kwargs = {
                "owner_id": -self.group_id,
                "from_group": 1,
                "message": compose_post(item),
                "guid": hashlib.md5(item.get("link", item.get("title", "")).encode()).hexdigest(),
            }
            if item.get("image"):
                attachment = self._upload_image(item["image"])
                if attachment:
                    kwargs["attachments"] = attachment
            call_with_retries(lambda: self.vk.wall.post(**kwargs))
            return True
        except Exception as e:
            logger.error("VK: %s", e)
            return False


def publish_to_all(item: dict, publishers: list) -> dict:
    results = {}
    for publisher in publishers:
        results[publisher.name] = publisher.publish(item)
        time.sleep(1)
    return results
