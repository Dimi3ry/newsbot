import io
import os

import pytest

from history import add_item, load_history, save_history, update_feed_health
from news import (
    categorize, clean_html, entry_timestamp, extract_image, find_duplicate,
    is_duplicate, is_quiet_time, is_russia_related,
)
from publishers import build_header, compose_post

ITEM = {
    "source": "ТАСС",
    "title": "Заголовок <b>опасный</b> & тест",
    "description": "Описание новости",
    "link": "https://example.com/news",
    "category": "экономика",
    "image": None,
}


def test_clean_html():
    assert clean_html("<p>Привет &amp; мир</p>") == "Привет & мир"


def test_categorize_economy():
    assert categorize("Курс рубля вырос до 100 за доллар") == "экономика"


def test_categorize_default():
    assert categorize("В городе открыли новый парк") == "общество"


def test_extract_image_thumbnail():
    assert extract_image({"media_thumbnail": [{"url": "http://x/img.jpg"}]}) == "http://x/img.jpg"


def test_extract_image_enclosure():
    entry = {"enclosures": [{"type": "image/jpeg", "href": "http://x/a.jpg"}]}
    assert extract_image(entry) == "http://x/a.jpg"


def test_extract_image_from_summary():
    assert extract_image({"summary": '<img src="http://x/b.png"> текст'}) == "http://x/b.png"


def test_extract_image_none():
    assert extract_image({}) is None


def test_duplicate_by_link():
    history = [{"link": "http://a", "title": "Совсем другой заголовок"}]
    assert is_duplicate({"link": "http://a", "title": "Новый"}, history) is True


def test_duplicate_fuzzy_title():
    history = [{"link": "http://a", "title": "Курс рубля вырос до 100 за доллар"}]
    item = {"link": "http://b", "title": "Курс рубля вырос до 100 за доллар!"}
    assert is_duplicate(item, history) is True


def test_not_duplicate():
    history = [{"link": "http://a", "title": "Курс рубля вырос"}]
    item = {"link": "http://b", "title": "В Казани открыли новый парк"}
    assert is_duplicate(item, history) is False


def test_load_missing(tmp_path):
    assert load_history(str(tmp_path / "no.json")) == {"items": []}


def test_roundtrip(tmp_path):
    path = str(tmp_path / "h.json")
    data = {"items": [{"link": "a", "title": "t"}]}
    save_history(data, path)
    assert load_history(path) == data


def test_trim():
    history = {"items": []}
    for i in range(10):
        add_item(history, {"title": str(i), "link": str(i),
                           "category": "общество", "source": "s"}, limit=5)
    assert len(history["items"]) == 5
    assert history["items"][0]["title"] == "5"


@pytest.mark.parametrize("hour,expected",
                         [(0, True), (3, True), (6, True), (7, False), (23, False)])
def test_quiet_hours(hour, expected):
    assert is_quiet_time(hour, 0, 7) is expected


def test_quiet_wrap_around():
    assert is_quiet_time(23, 23, 7) is True
    assert is_quiet_time(2, 23, 7) is True
    assert is_quiet_time(12, 23, 7) is False


def test_quiet_disabled():
    assert is_quiet_time(3, 0, 0) is False


def test_entry_timestamp_and_sort():
    import time as _time
    ts = _time.strptime("2026-12-10 12:00:00", "%Y-%m-%d %H:%M:%S")
    assert entry_timestamp({"published_parsed": ts}) > 0
    assert entry_timestamp({}) == 0.0
    items = [{"published": 1.0}, {"published": 3.0}, {"published": 2.0}]
    items.sort(key=lambda x: x.get("published", 0.0), reverse=True)
    assert [i["published"] for i in items] == [3.0, 2.0, 1.0]


def test_feed_health_alert_once_and_recovery():
    h = {}
    bad = {"u": {"ok": False, "source": "X"}}
    for _ in range(5):
        broken, _rec = update_feed_health(h, bad, 6)
        assert broken == []
    broken, _rec = update_feed_health(h, bad, 6)
    assert broken == ["u"]
    broken, _rec = update_feed_health(h, bad, 6)
    assert broken == []
    _broken, recovered = update_feed_health(h, {"u": {"ok": True}}, 6)
    assert recovered == ["u"]


def test_summarize_no_ellipsis():
    from summarize import summarize
    text = ("Центробанк поднял ключевую ставку до 21 процента годовых. "
            "Регулятор объяснил решение ростом инфляционных ожиданий. "
            "Следующее заседание совета директоров состоится в феврале. "
            "Аналитики ожидали сохранения ставки на прежнем уровне. "
            "Рынок отреагировал снижением индекса Мосбиржи.")
    result = summarize(text, 140, title="Центробанк поднял ключевую ставку")
    assert len(result) <= 140
    assert "…" not in result
    assert "..." not in result
    assert result[-1] in ".!?"


def test_summarize_keeps_order_and_essence():
    from summarize import summarize
    text = ("Курс рубля вырос до 100 за доллар на торгах в понедельник. "
            "Экспортёры увеличили продажу валютной выручки перед налоговым периодом. "
            "В среду состоится саммит по климату с участием сорока delegаций. "
            "Доллар укрепился к корзине мировых валют по итогам недели.")
    result = summarize(text, 160, title="Курс рубля вырос до 100 за доллар")
    assert "рубля" in result          # суть по заголовку попала в выжимку
    assert "…" not in result


def test_summarize_passthrough():
    from summarize import summarize
    assert summarize("Короткая новость целиком.", 500) == "Короткая новость целиком."


def test_summarize_giant_sentence():
    from summarize import summarize
    text = "Очень длинное предложение без точек, " * 30 + "конец"
    result = summarize(text, 100, title="тест")
    assert len(result) <= 101
    assert "…" not in result
    assert result.endswith(".")


def test_split_sentences_decimals():
    from summarize import split_sentences
    text = ("Инфляция составила 5.2 процента за месяц. "
            "Это максимум с начала года по данным Росстата.")
    parts = split_sentences(text)
    assert len(parts) == 2
    assert "5.2" in parts[0]


def test_compose_no_ellipsis_long_text():
    item = dict(ITEM, full_text="Ситуация на рынке остаётся стабильной. " * 200)
    post = compose_post(item, 950)
    assert len(post) <= 950
    assert "…" not in post
    assert post.rstrip()[-1] in ".!?"


def test_compose_no_links():
    item = dict(ITEM, full_text="Текст статьи. " * 50)
    post = compose_post(item, 950)
    assert "http://" not in post
    assert "https://" not in post
    assert "example.com" not in post


def test_compose_long_title():
    item = dict(ITEM, title="Д" * 500, full_text="Текст. " * 100)
    assert len(compose_post(item, 950)) <= 950


def test_compose_fallback_description():
    post = compose_post(ITEM, 950)  # нет full_text → берётся description
    assert "Описание новости" in post


def test_fetch_full_text(monkeypatch):
    import fulltext
    page = "<html><body><article><p>" + "Текст новости. " * 50 + "</p></article></body></html>"

    class R:
        text = page
        apparent_encoding = "utf-8"
        def raise_for_status(self):
            pass

    monkeypatch.setattr(fulltext.requests, "get", lambda *a, **k: R())
    result = fulltext.fetch_full_text("http://x")
    assert result and "Текст новости" in result


def test_fetch_full_text_fail(monkeypatch):
    import fulltext

    def boom(*a, **k):
        raise RuntimeError("net down")

    monkeypatch.setattr(fulltext.requests, "get", boom)
    assert fulltext.fetch_full_text("http://x") is None


def test_wrap_words():
    pytest.importorskip("PIL")
    from cards import wrap_words
    assert wrap_words("aaa bbb ccc ddd", 70, lambda s: len(s) * 10) == ["aaa bbb", "ccc ddd"]


def test_make_card():
    pytest.importorskip("PIL")
    try:
        from cards import ensure_font, make_card
        ensure_font()
    except Exception:
        pytest.skip("нет шрифта/сети")
    from PIL import Image
    path = make_card("Курс рубля обновил максимум за год", "экономика", "РБК")
    assert os.path.exists(path)
    with Image.open(path) as im:
        assert im.size == (1280, 720)


def test_is_russia_related_positive():
    assert is_russia_related("Путин провёл совещание по экономике") is True
    assert is_russia_related("Курс рубля вырос на торгах в Москве") is True
    assert is_russia_related("Сборная России по хоккею вышла в финал") is True
    assert is_russia_related("Газпром увеличил поставки в Китай") is True
    assert is_russia_related("В Новосибирске открыли новый метрополитен") is True


def test_is_russia_related_negative():
    assert is_russia_related("Biden meets with European leaders in Brussels") is False
    assert is_russia_related("Apple представила новый iPhone в Калифорнии") is False
    assert is_russia_related("Финал Лиги чемпионов пройдёт в Стамбуле") is False


@pytest.mark.parametrize("title", [
    "Франция усиливает охрану границ",
    "Новый тип вакцины показал эффективность",
    "Наша сборная готовится к турниру",
    "Вкусный рецепт на каждый день",
    "Читатели выбрали лучшую книгу года",
    "Иностранные компании уходят с рынка",
    "Транспорт в Берлине остановился",
    "Иран назвал условие завершения войны",
    "Мерц заявил о новой фазе в конфликте",
    "Хоккеист Овечкин считает, что не заслуживает награды",
    "Глава Минторга США отверг обвинения по делу о чипах",
    "ТЦК заблокировали движение в нескольких регионах Украины",
    "Конгресс преодолел вето Трампа на раскрытие материалов",
    "«Яндекс» устранил причину списаний денег у пользователей",
])
def test_russia_filter_no_false_positives(title):
    assert is_russia_related(title) is False


@pytest.mark.parametrize("title", [
    "Путин провёл совещание по экономике",
    "Курс рубля вырос на торгах в Москве",
    "Сборная России по хоккею вышла в финал",
    "Газпром увеличил поставки в Китай",
    "В Новосибирске открыли новый метрополитен",
    "В МИД России удивились словам посла Японии",
    "РФ надеется на конструктивный диалог",
    "В Махачкале на рынке отключили газ",
    "В ДНР за сутки пострадали четыре человека",
    "Бойцы СВО вернулись домой",
    "В Калмыкии трудоустроили ветеранов",
    "Совет Федерации одобрил закон",
    "ЦБ сохранил ключевую ставку",
    "В Чите открыли новый театр",
])
def test_russia_filter_true_positives(title):
    assert is_russia_related(title) is True


@pytest.mark.parametrize("title,expected", [
    ("В центре Парижа открыли музей", "общество"),
    ("Банкет в честь победы", "общество"),
    ("Оценка рисков для рынка", "общество"),
    ("Газета опубликовала расследование", "общество"),
    ("Курс доллара снизился", "экономика"),
    ("Цена нефти выросла", "экономика"),
    ("Путин провёл совещание", "политика"),
    ("Хоккеист забил гол в матче", "спорт"),
    ("Запуск новой ракеты-носителя", "технологии"),
    ("В городе произошёл пожар", "происшествия"),
])
def test_categorize_no_false_matches(title, expected):
    assert categorize(title) == expected


def test_summarize_passthrough_fixes_ending():
    from summarize import summarize
    assert summarize("Короткая новость без точки...", 500) == "Короткая новость без точки."
    assert summarize("Короткая новость без точки", 500) == "Короткая новость без точки."
    assert summarize("Новость!", 500) == "Новость!"


def test_summarize_never_exceeds_budget():
    from summarize import summarize
    for text in ["а" * 10, "Очень длинное предложение без точек, " * 30 + "конец",
                 "Предложение первое есть. Второе предложение тоже есть."]:
        for budget in (1, 5, 20, 50):
            result = summarize(text, budget, title="тест")
            assert len(result) <= budget
            assert "…" not in result
            if result:
                assert result[-1] in ".!?"


def test_compose_summary_not_cut_mid_sentence():
    first = "Первое предложение новости целиком и полностью."
    second = "Второе предложение тоже довольно длинное для проверки."
    item = dict(ITEM, summary=f"{first} {second}")
    limit = len(build_header("экономика")) + len(ITEM["title"]) + 2 + len(first) + 5
    post = compose_post(item, limit)
    assert len(post) <= limit
    assert post.endswith(first)


def test_compose_very_long_title_within_limit():
    item = dict(ITEM, title="Д" * 1500, full_text="Текст. " * 100)
    post = compose_post(item, 950)
    assert len(post) <= 950
    assert "…" not in post


def test_history_tracks_published_platforms():
    history = {"items": []}
    item = {"title": "Новость", "link": "http://a", "category": "общество", "source": "s"}
    add_item(history, item, limit=10, published_to=["telegram"])
    record = find_duplicate({"title": "Новость", "link": "http://b"}, history["items"])
    assert record["published_to"] == ["telegram"]


def test_run_news_retries_only_failed_platform(tmp_path, monkeypatch):
    import time as _time

    import bot
    import config

    item = {
        "source": "ТАСС",
        "title": "Путин провёл совещание по экономике",
        "description": "Подробное описание новости про экономику России. " * 10,
        "link": "https://example.com/news",
        "image": None,
        "category": "политика",
        "published": 1.0,
    }
    hist_path = str(tmp_path / "history.json")
    monkeypatch.setattr(config, "HISTORY_FILE", hist_path)
    monkeypatch.setattr(config, "FULLTEXT_ENABLED", False)
    monkeypatch.setattr(config, "MIN_SUMMARY_CHARS", 20)
    monkeypatch.setattr(bot, "fetch_news", lambda *a, **k: ([dict(item)], {}))
    monkeypatch.setattr(bot, "make_card", lambda *a, **k: "card.png")
    monkeypatch.setattr(bot, "notify_owner", lambda text: None)
    monkeypatch.setattr(_time, "sleep", lambda s: None)

    class FakePublisher:
        def __init__(self, name, ok):
            self.name, self.ok = name, ok
            self.calls = 0

        def publish(self, it):
            self.calls += 1
            return self.ok

    tg, vk = FakePublisher("telegram", True), FakePublisher("vk", False)
    bot.run_news([tg, vk], force=True)
    saved = load_history(hist_path)
    assert saved["items"][0]["published_to"] == ["telegram"]
    assert (tg.calls, vk.calls) == (1, 1)

    # Второй запуск: новость уже в TG — досылаем только в VK
    vk.ok = True
    bot.run_news([tg, vk], force=True)
    saved = load_history(hist_path)
    assert saved["items"][0]["published_to"] == ["telegram", "vk"]
    assert (tg.calls, vk.calls) == (1, 2)

    # Третий запуск: всё опубликовано — не публикуем повторно
    bot.run_news([tg, vk], force=True)
    assert (tg.calls, vk.calls) == (1, 2)


# --- Повторы и отправка фото ---

def test_call_with_retries_retries_transient(monkeypatch):
    import publishers
    monkeypatch.setattr(publishers.time, "sleep", lambda s: None)
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise ConnectionError("boom")
        return "ok"

    assert publishers.call_with_retries(flaky, attempts=3) == "ok"
    assert calls["n"] == 3


def test_call_with_retries_no_retry_on_client_error(monkeypatch):
    import publishers
    from telebot.apihelper import ApiTelegramException
    monkeypatch.setattr(publishers.time, "sleep", lambda s: None)
    calls = {"n": 0}

    def bad():
        calls["n"] += 1
        raise ApiTelegramException(
            "sendMessage", None, {"error_code": 400, "description": "Bad Request"}
        )

    with pytest.raises(ApiTelegramException):
        publishers.call_with_retries(bad, attempts=3)
    assert calls["n"] == 1


def test_retry_after_from_telegram_429(monkeypatch):
    import publishers
    from telebot.apihelper import ApiTelegramException
    sleeps = []
    monkeypatch.setattr(publishers.time, "sleep", lambda s: sleeps.append(s))

    def limited():
        raise ApiTelegramException(
            "sendMessage", None,
            {"error_code": 429, "description": "Too Many Requests",
             "parameters": {"retry_after": 7}},
        )

    with pytest.raises(ApiTelegramException):
        publishers.call_with_retries(limited, attempts=2)
    assert sleeps == [7.0]


def test_prepare_image_converts_to_jpeg(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image
    from publishers import prepare_image
    src = tmp_path / "alpha.png"
    Image.new("RGBA", (3000, 1000), (255, 0, 0, 128)).save(src)
    result = prepare_image(str(src))
    assert result is not None
    data, filename = result
    assert filename == "image.jpg"
    assert data[:2] == b"\xff\xd8"
    with Image.open(io.BytesIO(data)) as img:
        assert img.format == "JPEG"
        assert max(img.size) == 1920


def test_prepare_image_bad_bytes(tmp_path):
    pytest.importorskip("PIL")
    from publishers import prepare_image
    bad = tmp_path / "bad.jpg"
    bad.write_bytes(b"not an image")
    assert prepare_image(str(bad)) is None


def test_telegram_sends_photo_file_with_retry(monkeypatch):
    import publishers
    calls = []
    monkeypatch.setattr(publishers.time, "sleep", lambda s: None)
    monkeypatch.setattr(publishers, "prepare_image", lambda src: (b"jpegdata", "image.jpg"))

    class FakeBot:
        def send_photo(self, chat_id, photo, caption=None):
            calls.append(("photo", chat_id, getattr(photo, "name", str(photo))))
            if len(calls) == 1:
                raise ConnectionError("temporary")
            return True

        def send_message(self, *a, **k):
            calls.append(("message",))
            return True

    pub = object.__new__(publishers.TelegramPublisher)
    pub.bot = FakeBot()
    pub.channel_id = "@chan"
    ok = pub.publish({
        "title": "Путин провёл совещание", "category": "политика",
        "summary": "Короткая выжимка новости.", "image": "http://x/pic.jpg",
    })
    assert ok is True
    assert [c[0] for c in calls] == ["photo", "photo"]
    assert calls[0][2] == "image.jpg"


def test_telegram_falls_back_to_text_on_photo_failure(monkeypatch):
    import publishers
    from telebot.apihelper import ApiTelegramException
    calls = []
    monkeypatch.setattr(publishers.time, "sleep", lambda s: None)
    monkeypatch.setattr(publishers, "prepare_image", lambda src: None)

    class FakeBot:
        def send_photo(self, *a, **k):
            calls.append("photo_url")
            raise ApiTelegramException(
                "sendPhoto", None, {"error_code": 400, "description": "Bad Request"}
            )

        def send_message(self, *a, **k):
            calls.append("message")
            return True

    pub = object.__new__(publishers.TelegramPublisher)
    pub.bot = FakeBot()
    pub.channel_id = "@chan"
    ok = pub.publish({
        "title": "Заголовок", "category": "общество",
        "summary": "Выжимка новости.", "image": "http://x/pic.jpg",
    })
    assert ok is True
    assert calls == ["photo_url", "message"]


def test_vk_retries_wall_post(monkeypatch):
    import publishers
    monkeypatch.setattr(publishers.time, "sleep", lambda s: None)
    attempts = []

    class FakeWall:
        def post(self, **kw):
            attempts.append(kw)
            if len(attempts) == 1:
                raise ConnectionError("net")
            return {"post_id": 1}

    class FakeVK:
        wall = FakeWall()

    pub = object.__new__(publishers.VKPublisher)
    pub.vk = FakeVK()
    pub.group_id = 123
    ok = pub.publish({
        "title": "Заголовок", "category": "общество", "summary": "Выжимка новости.",
    })
    assert ok is True
    assert len(attempts) == 2
    assert attempts[0]["owner_id"] == -123


# --- Улучшенная выжимка ---

def test_summarize_strips_links_and_boilerplate():
    from summarize import summarize
    text = ("ЦБ сохранил ключевую ставку на прежнем уровне. "
            "Подписывайтесь на наш канал в Telegram и читайте новости первыми. "
            "Подробности на https://example.com/news сегодня. "
            "Регулятор отметил замедление инфляции в стране.")
    result = summarize(text, 300, title="ЦБ сохранил ключевую ставку")
    assert "http" not in result and "example.com" not in result
    assert "Подписывайтесь" not in result
    assert result.endswith(".")


def test_summarize_avoids_duplicate_sentences():
    from summarize import summarize
    a = "Центробанк сохранил ключевую ставку на прежнем уровне."
    dup = "Ключевую ставку Центробанк сохранил на прежнем уровне."
    b = "Аналитики ожидали такого решения регулятора по итогам заседания."
    result = summarize(f"{a} {dup} {b}", len(a) + len(b) + 5, title="ЦБ сохранил ставку")
    assert a in result
    assert b in result
    assert dup not in result


def test_split_sentences_abbreviations():
    from summarize import split_sentences
    text = ("Цена выросла до 100 руб. Вчера об этом сообщили в министерстве. "
            "А. С. Пушкин родился в Москве и написал много произведений.")
    parts = split_sentences(text)
    assert any("100 руб. Вчера" in p for p in parts)
    assert any(p.startswith("А. С. Пушкин") for p in parts)
