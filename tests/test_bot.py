import os

import pytest

from history import add_item, load_history, save_history, update_feed_health
from news import categorize, clean_html, entry_timestamp, extract_image, is_duplicate, is_quiet_time, is_russia_related
from publishers import compose_post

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
