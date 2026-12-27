import os
from datetime import timedelta, timezone

# Telegram
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
CHANNEL_ID = os.getenv("CHANNEL_ID", "")
OWNER_CHAT_ID = os.getenv("OWNER_CHAT_ID", "")

# ВКонтакте
VK_ACCESS_TOKEN = os.getenv("VK_ACCESS_TOKEN", "")
VK_GROUP_ID = os.getenv("VK_GROUP_ID", "")

BRAND_NAME = "ЧЕСТНО | НОВОСТИ"
HISTORY_FILE = "news_history.json"
MSK = timezone(timedelta(hours=3))

RSS_FEEDS = [
    {"url": "https://ria.ru/export/rss2/archive/index.xml", "source": "РИА Новости"},
    {"url": "https://tass.ru/rss/v2.xml", "source": "ТАСС"},
    {"url": "https://lenta.ru/rss", "source": "Lenta.ru"},
    {"url": "https://rssexport.rbc.ru/rbcnews/news/30/full.rss", "source": "РБК"},
    {"url": "https://www.kommersant.ru/RSS/news.xml", "source": "Коммерсантъ"},
    {"url": "https://www.interfax.ru/rss.asp", "source": "Интерфакс"},
]

MAX_HISTORY = 500
MAX_POSTS_PER_RUN = 1      # ровно 1 новость за запуск
FETCH_PER_FEED = 15
FUZZY_THRESHOLD = 0.85
POST_DELAY_SECONDS = 3

# Тихий час (МСК): с QUIET_START до QUIET_END. start == end -> отключён
QUIET_START = 0
QUIET_END = 7

FEED_FAIL_THRESHOLD = 6
FEED_TIMEOUT = 15

# Новости старше не публикуем
MAX_NEWS_AGE_HOURS = 12
# Повтор неудачной публикации: не больше попыток на платформу и не позже N часов
MAX_PLATFORM_ATTEMPTS = 3
RETRY_MAX_AGE_HOURS = 6
MAX_FAILED_PER_RUN = 3     # новых новостей, не ушедших никуда, за один запуск

# Алерт, если публикаций не было N часов подряд (в активные часы)
NO_POST_ALERT_HOURS = 6

# Выбор новости: вес важности и свежести
IMPORTANCE_FRESHNESS_HOURS = 12   # за сколько часов новость теряет половину веса свежести
EVENT_DEDUP_THRESHOLD = 0.65      # порог «одно событие разными словами»

# Полный текст новости (скачивается, затем выжимается)
FULLTEXT_ENABLED = True
FULLTEXT_TIMEOUT = 15
FULLTEXT_MIN_CHARS = 200

# Один пост = фото + текст в подписи. Лимит подписи TG 1024, берём запас.
POST_TEXT_LIMIT = 950

# Фильтры
MIN_SUMMARY_CHARS = 120    # минимум символов в выжимке (иначе — кликбейт без содержания)

# Ретраи публикации и загрузки картинок
PUBLISH_RETRIES = 3            # всего попыток на операцию (429/5xx/сеть)
RETRY_BASE_DELAY = 2.0         # базовая пауза перед повтором, сек (растёт экспоненциально)
IMAGE_DOWNLOAD_TIMEOUT = 15
IMAGE_MAX_BYTES = 15 * 1024 * 1024
IMAGE_MAX_SIDE = 1920          # максимальная сторона фото после сжатия (запасной профиль)

# Профили картинок под площадки: сторона и кроп (ширина, высота) или None
IMAGE_PROFILES = {
    "telegram": {"max_side": 1280, "aspect": None},
    "vk": {"max_side": 1280, "aspect": (16, 9)},
}

# Фирменные карточки (когда в новости нет фото)
CARD_W, CARD_H = 1280, 720
CARD_BG = "#12294A"
CARD_FG = "#FFFFFF"
CARD_ACCENT = "#D93A3A"
# Акцентные схемы по категориям: (фон, акцент). Фон карточки — фирменный синий.
CARD_THEMES = {
    "политика": ("#12294A", "#E2574C"),
    "экономика": ("#12294A", "#E8B04B"),
    "спорт": ("#12294A", "#4CC38A"),
    "технологии": ("#12294A", "#9B85F5"),
    "происшествия": ("#12294A", "#F58A4B"),
    "общество": ("#12294A", "#6DB3F2"),
}
CARD_WATERMARK = "@chesno_news"    # водяной знак на карточке
CARD_WATERMARK_ALPHA = 34          # прозрачность водяного знака (0-255)
CARDS_DIR = "cards"
FONTS_DIR = "fonts"
FONT_URL = "https://github.com/google/fonts/raw/main/ofl/ptserif/PT_Serif-Web-Bold.ttf"
