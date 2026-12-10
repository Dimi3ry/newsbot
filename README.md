# 📰 ЧЕСТНО | НОВОСТИ

[![News Bot](https://github.com/USERNAME/chestno-news-bot/actions/workflows/news.yml/badge.svg)](https://github.com/USERNAME/chestno-news-bot/actions/workflows/news.yml)
[![Tests](https://github.com/USERNAME/chestno-news-bot/actions/workflows/tests.yml/badge.svg)](https://github.com/USERNAME/chestno-news-bot/actions/workflows/tests.yml)

Новостной бот: RSS (РИА, ТАСС, Lenta, РБК, Коммерсантъ, Интерфакс) → **Telegram + ВКонтакте**.
GitHub Actions + cron-job.org. Без сервера.

## Формат поста
- Одно сообщение: фото из новости + выжимка сути (главные предложения целиком)
- Без кнопок, без ссылок на источник, без многоточий — текст заканчивается точкой
- Нет фото в RSS — фирменная карточка в стиле бренда
- 1 новость за запуск, самые свежие вперёд, дедупликация по ссылкам и заголовкам
- Тихий час 00:00–07:00 МСК
- Алерты владельцу в Telegram, мониторинг «молчащих» лент
- История в кэше Actions, тесты + ruff в CI

## Секреты (Settings → Secrets and variables → Actions)
| Секрет | Описание |
|--------|----------|
| `BOT_TOKEN` | Токен Telegram-бота (@BotFather) |
| `CHANNEL_ID` | @username или ID канала (бот — админ с правом постинга) |
| `OWNER_CHAT_ID` | Личный Telegram ID владельца (@userinfobot) |
| `VK_ACCESS_TOKEN` | Токен сообщества VK (права: wall, photos) |
| `VK_GROUP_ID` | Числовой ID сообщества (без минуса) |

## Запуск
Расписание в cron-job.org: POST на
`https://api.github.com/repos/USERNAME/chestno-news-bot/actions/workflows/news.yml/dispatches`
Body: `{"ref":"main","inputs":{"force":"false"}}`
Ручной запуск: Actions → News Bot → Run workflow.
