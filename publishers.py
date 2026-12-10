import io
import logging
import time

import requests
import telebot
import vk_api
from vk_api.upload import VkUpload

from config import BRAND_NAME, POST_TEXT_LIMIT
from news import CATEGORY_EMOJI
from summarize import summarize

logger = logging.getLogger(__name__)


def compose_post(item: dict, limit: int = POST_TEXT_LIMIT) -> str:
    """Шапка + заголовок + выжимка. Без ссылок, без многоточий,
    заканчивается целым предложением. Гарантированно <= limit."""
    category = item.get("category", "общество")
    emoji = CATEGORY_EMOJI.get(category, "📰")
    header = f"📰 {BRAND_NAME}\n{emoji} #{category}\n\n"
    title = (item.get("title") or "").strip()

    # Готовая выжимка (сделана в bot.py) либо полный текст / описание
    body = (item.get("summary")
            or item.get("full_text")
            or item.get("description")
            or "").strip()

    budget = limit - len(header) - len(title) - 2
    if item.get("summary"):  # уже сжато — просто вставляем
        body = body[:max(budget, 0)]
    else:
        body = summarize(body, max(budget, 0), title=title)

    post = header + title
    if body:
        post += "\n\n" + body
    return post


class TelegramPublisher:
    name = "telegram"

    def __init__(self, token: str, channel_id: str):
        self.bot = telebot.TeleBot(token)
        self.channel_id = channel_id

    def publish(self, item: dict) -> bool:
        text = compose_post(item)
        # 1) Фото + текст в подписи = одно сообщение
        if item.get("image"):
            try:
                if str(item["image"]).startswith(("http://", "https://")):
                    self.bot.send_photo(self.channel_id, item["image"], caption=text)
                else:
                    with open(item["image"], "rb") as photo:
                        self.bot.send_photo(self.channel_id, photo, caption=text)
                return True
            except Exception as e:
                logger.warning("TG: фото не отправилось (%s), шлю текстом", e)
        # 2) Запасной вариант: одно текстовое сообщение
        try:
            self.bot.send_message(self.channel_id, text, disable_web_page_preview=True)
            return True
        except Exception as e:
            logger.error("Telegram: %s", e)
            return False


class VKPublisher:
    name = "vk"

    def __init__(self, token: str, group_id: str):
        self.session = vk_api.VkApi(token=token)
        self.vk = self.session.get_api()
        self.upload = VkUpload(self.session)
        self.group_id = int(group_id)

    def _upload_image(self, image: str) -> str | None:
        try:
            if str(image).startswith(("http://", "https://")):
                resp = requests.get(image, timeout=15)
                resp.raise_for_status()
                data = resp.content
            else:
                with open(image, "rb") as f:
                    data = f.read()
            photo = self.upload.photo_wall([io.BytesIO(data)], group_id=self.group_id)[0]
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
            }
            if item.get("image"):
                attachment = self._upload_image(item["image"])
                if attachment:
                    kwargs["attachments"] = attachment
            self.vk.wall.post(**kwargs)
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
