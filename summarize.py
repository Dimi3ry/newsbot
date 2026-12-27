"""Экстрактивная выжимка: главные предложения новости целиком, без обрывов."""
import math
import re
from collections import Counter

# Граница предложения: . ! ? … + пробел + заглавная буква/кавычка.
# Не режет десятичные дроби (5.2) и сокращения с маленькой буквы (г. Москва).
_SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+(?=[A-ZА-ЯЁ«\"])")
_WORD = re.compile(r"[а-яёa-z0-9]+")
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_ABBREV_TAIL = re.compile(r"(?<![А-Яа-яЁёA-Za-z])([А-Яа-яЁёA-Za-z]{1,5})\.$")
_BOILERPLATE = re.compile(
    r"^(?:читайте(?:\s+также)?|смотрите(?:\s+также)?|подписывайтесь|подпишитесь|"
    r"новости партн[её]ров|реклама\b|фото:|видео:|источник:|"
    r"материал подготовил|нашли опечатку|следите за новостями|"
    r"больше новостей|теги:)",
    re.IGNORECASE,
)
# Сокращения, после которых точка не завершает предложение.
_ABBREV = {
    "г", "гг", "ул", "д", "кв", "руб", "млн", "млрд", "тыс", "коп", "чел",
    "им", "просп", "пер", "обл", "ст", "п", "пп", "см", "др", "т", "е", "к",
    "напр", "мин", "сек", "ч", "экз", "рис", "табл", "стр", "с", "н", "э",
    "тов", "проф", "акад", "ген", "полк", "кап", "лейт", "серж",
}
_STOP = {
    "и", "в", "во", "не", "что", "он", "на", "я", "с", "со", "как", "а", "то",
    "все", "она", "так", "его", "но", "да", "ты", "к", "у", "же", "вы", "за",
    "бы", "по", "ее", "мне", "было", "вот", "от", "меня", "о", "из", "ему",
    "теперь", "когда", "даже", "ну", "ли", "если", "уже", "или", "ни", "быть",
    "был", "него", "до", "вас", "нибудь", "опять", "уж", "вам", "ведь", "там",
    "потом", "себя", "ничего", "ей", "может", "они", "тут", "где", "есть",
    "надо", "ней", "для", "мы", "тебя", "их", "чем", "была", "сам", "чтоб",
    "без", "будто", "чего", "раз", "тоже", "себе", "под", "будет", "тогда",
    "кто", "этот", "того", "потому", "этого", "какой", "ним", "этом", "мой",
    "всех", "них", "можно", "при", "наконец", "два", "об", "другой", "хоть",
    "после", "над", "больше", "тот", "через", "эти", "нас", "про", "всего",
    "какая", "много", "три", "эту", "моя", "перед", "иногда", "лучше", "чуть",
    "том", "такой", "им", "более", "всю", "между", "это", "также", "года",
    "году", "сообщает", "сообщается", "заявил", "заявила", "словам",
}


_MONTH = r"(?:янв|фев|мар|апр|ма[йя]|июн|июл|авг|сен|окт|ноя|дек)[а-я]*\.?"
# «МОСКВА, 27 декабря. /ТАСС/.», «МОСКВА, 27 дек — РИА Новости.»,
# «Москва. 27 декабря. INTERFAX.RU -»
_DATELINE = re.compile(
    r"^\s*[А-ЯЁ][А-ЯЁа-яё\- ]{1,40}[,.]\s*\d{1,2}\s+" + _MONTH
    + r"(?:\s+\d{4}(?:\s*г\.)?)?[\s.,]*"
    r"(?:/[^/]{1,60}/\.?"
    r"|[—–-]\s*РИА Новости(?:[/,][^.]{1,60})?\."
    r"|INTERFAX\.RU\s*[—–-])\s*"
)


def strip_dateline(text: str) -> str:
    """Убирает служебное начало агентской заметки (город, дата, агентство)."""
    return _DATELINE.sub("", text or "")


def _clean_text(text: str) -> str:
    text = strip_dateline(text)
    text = _URL_RE.sub(" ", text or "")
    return re.sub(r"\s+", " ", text).strip()


def _ends_with_abbrev(part: str) -> bool:
    match = _ABBREV_TAIL.search(part)
    if not match:
        return False
    token = match.group(1)
    return token.lower() in _ABBREV or (len(token) == 1 and token.isupper())


def _is_boilerplate(sentence: str) -> bool:
    return bool(_BOILERPLATE.match(sentence.strip()))


def split_sentences(text: str) -> list[str]:
    text = _clean_text(text)
    if not text:
        return []
    raw = [p.strip() for p in _SENT_SPLIT.split(text) if p.strip()]
    merged: list[str] = []
    for part in raw:
        if merged and _ends_with_abbrev(merged[-1]):
            merged[-1] = f"{merged[-1]} {part}"
        else:
            merged.append(part)
    return [s for s in merged if len(s) >= 20 and not _is_boilerplate(s)]


def _words(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if len(w) > 2 and w not in _STOP]


def _finalize(text: str) -> str:
    """Убирает хвостовые многоточия и гарантирует точку/!/? в конце."""
    result = (text or "").strip().lstrip(".,;:— ")
    result = result.rstrip("…. ").rstrip()
    if result and result[-1] not in ".!?":
        result += "."
    return result


def _fallback_cut(sentence: str, budget: int) -> str:
    """Одно гигантское предложение: режем по запятой/пробелу, ставим точку."""
    if budget <= 1:
        return ""
    cut = sentence[:budget - 1].rstrip()
    for sep in (",", ";", " —", " "):
        pos = cut.rfind(sep)
        if pos >= budget // 2:
            cut = cut[:pos]
            break
    cut = cut.rstrip(" ,;:-—.…!?")
    if not cut:
        cut = sentence[:budget - 1].rstrip(" ,;:-—.…!?")
    return cut + "."


def _similarity(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def summarize(text: str, budget: int, title: str = "") -> str:
    """Главные предложения целиком, в исходном порядке, суммарно <= budget.

    Оценка предложений: TF-IDF-веса значимых слов + совпадение с заголовком +
    бонус за позицию в начале текста и наличие цифр/фактов. При выборе
    штрафуем похожие на уже выбранные предложения, чтобы не дублировать смысл.
    """
    text = _clean_text(text)
    if budget <= 0:
        return ""
    raw_parts = [p.strip() for p in _SENT_SPLIT.split(text) if p.strip()]
    has_boilerplate = any(_is_boilerplate(p) for p in raw_parts)
    if len(text) <= budget and not has_boilerplate:
        candidate = _finalize(text)
        if len(candidate) <= budget:
            return candidate

    sentences = split_sentences(text)
    if not sentences:
        if has_boilerplate:
            kept = " ".join(p for p in raw_parts if not _is_boilerplate(p))
            return _fallback_cut(kept, budget) if kept else ""
        return _fallback_cut(text, budget)

    words_per_sentence = [_words(s) for s in sentences]
    n = len(sentences)
    df = Counter(w for ws in words_per_sentence for w in set(ws))
    idf = {w: math.log((n + 1) / (df[w] + 1)) + 1.0 for w in df}
    title_words = set(_words(title))

    scores = []
    for i, ws in enumerate(words_per_sentence):
        if not ws:
            scores.append(0.0)
            continue
        base = sum(idf[w] for w in ws) / math.sqrt(len(ws))
        overlap = sum(idf.get(w, 1.0) for w in set(ws) & title_words)
        position_bonus = 1.5 if i == 0 else (1.15 if i < 3 else 1.0)
        numbers = len(re.findall(r"\d+", sentences[i]))
        fact_bonus = 1.0 + 0.08 * min(numbers, 5)
        scores.append((base + 2.0 * overlap) * position_bonus * fact_bonus)

    word_sets = [set(ws) for ws in words_per_sentence]
    chosen, used = [], 0
    remaining = set(range(n))
    while remaining:
        best_i, best_val = None, -1.0
        for i in remaining:
            if scores[i] <= 0:
                continue
            need = len(sentences[i]) + (1 if chosen else 0)
            if used + need > budget:
                continue
            similarity = max((_similarity(word_sets[i], word_sets[j]) for j in chosen),
                             default=0.0)
            value = scores[i] * (1.0 - 0.7 * similarity)
            if value > best_val:
                best_i, best_val = i, value
        if best_i is None:
            break
        used += len(sentences[best_i]) + (1 if chosen else 0)
        chosen.append(best_i)
        remaining.remove(best_i)

    if not chosen:  # даже лучшее предложение не влезает целиком
        best_any = max(range(n), key=lambda i: scores[i])
        return _fallback_cut(sentences[best_any], budget)

    chosen.sort()  # возвращаем порядок оригинала — связное чтение
    result = _finalize(" ".join(sentences[i] for i in chosen))
    if len(result) > budget:  # редкий случай: завершающая точка вышла за бюджет
        result = _fallback_cut(result, budget)
    return result
