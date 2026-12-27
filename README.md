# 📰 ЧЕСТНО | НОВОСТИ

[![News Bot](https://github.com/Dimi3ry/newsbot/actions/workflows/news.yml/badge.svg)](https://github.com/Dimi3ry/newsbot/actions/workflows/news.yml)
[![Tests](https://github.com/Dimi3ry/newsbot/actions/workflows/tests.yml/badge.svg)](https://github.com/Dimi3ry/newsbot/actions/workflows/tests.yml)

Новостной бот: RSS (РИА, ТАСС, Lenta, РБК, Коммерсантъ, Интерфакс) → **Telegram + ВКонтакте**.
GitHub Actions + cron-job.org. Без сервера.

## Формат поста
- Одно сообщение: фото из новости + выжимка сути (главные предложения целиком)
- Без кнопок, ссылок и многоточий; в конце строка «Источник: …»
- Новости старше 12 часов не публикуются; повторов неудачной публикации не больше 3 и не позже 6 часов
- Нет фото в RSS или оно не скачалось — фирменная карточка в стиле логотипа: глубокий синий фон с фактурой, шрифт PT Serif, блок «ЧЕСТНО / НОВОСТИ», акцент под категорию, водяной знак `@chesno_news`
- 1 новость за запуск: выбор по важности (ключевые события, источник, категория, цифры) с учётом свежести, а не просто самая новая
- Дедупликация по ссылкам, похожим заголовкам и событиям из разных лент (синонимы + пересечение значимых слов)
- Фото готовится отдельно под площадки: Telegram — до 1280 px, VK — кроп 16:9 1280×720
- Тихий час 00:00–07:00 МСК
- Алерты владельцу в Telegram: «молчащие» ленты, ошибки публикации, отсутствие публикаций дольше 6 часов, сбой сохранения истории в CI
- Повторы при временных ошибках Telegram/VK (429/5xx/сеть), фото скачивается и сжимается перед отправкой
- Выжимка: TF-IDF + позиция + совпадение с заголовком, без дублей предложений, ссылок и рекламных хвостов
- История хранится в ветке `state` репозитория (не в кэше Actions), тесты + ruff в CI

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
`https://api.github.com/repos/Dimi3ry/newsbot/actions/workflows/news.yml/dispatches`
Body: `{"ref":"main","inputs":{"force":"false"}}`
Ручной запуск: Actions → News Bot → Run workflow.

## История
`news_history.json` хранится в отдельной ветке `state` (её создаёт и обновляет сам workflow
через `GITHUB_TOKEN`). Кэш Actions больше не используется, поэтому история не вытесняется.
Для сохранения истории в Settings → Actions → General → Workflow permissions должно быть
разрешено **Read and write permissions** (в workflow уже указано `permissions: contents: write`).
