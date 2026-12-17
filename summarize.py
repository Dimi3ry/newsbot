"""Экстрактивная выжимка: главные предложения новости целиком, без обрывов."""
import math
import re
from collections import Counter

# Граница предложения: . ! ? … + пробел + заглавная буква.
# Не режет десятичные дроби (5.2) и сокращения с маленькой буквы (г. Москва).
_SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+(?=[A-ZА-ЯЁ«\"])")
_WORD = re.compile(r"[а-яёa-z0-9]+")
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


def split_sentences(text: str) -> list[str]:
    parts = _SENT_SPLIT.split((text or "").strip())
    return [p.strip() for p in parts if len(p.strip()) >= 20]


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


def summarize(text: str, budget: int, title: str = "") -> str:
    """Главные предложения целиком, в исходном порядке, суммарно <= budget."""
    text = (text or "").strip()
    if budget <= 0:
        return ""
    if len(text) <= budget:
        candidate = _finalize(text)
        if len(candidate) <= budget:
            return candidate

    sentences = split_sentences(text)
    if not sentences:
        return _fallback_cut(text, budget)

    freq = Counter(w for s in sentences for w in _words(s))
    title_words = set(_words(title))
    n = len(sentences)

    scores = []
    for i, s in enumerate(sentences):
        ws = _words(s)
        if not ws:
            scores.append(0.0)
            continue
        base = sum(freq[w] for w in ws) / math.sqrt(len(ws))
        overlap = len(set(ws) & title_words)
        position_bonus = 1.5 if i == 0 else (1.15 if i < 3 else 1.0)
        scores.append((base + 2.0 * overlap) * position_bonus)

    order = sorted(range(n), key=lambda i: scores[i], reverse=True)
    chosen, used = [], 0
    for i in order:
        need = len(sentences[i]) + (1 if chosen else 0)
        if used + need <= budget:
            chosen.append(i)
            used += need

    if not chosen:  # даже лучшее предложение не влезает целиком
        return _fallback_cut(sentences[order[0]], budget)

    chosen.sort()  # возвращаем порядок оригинала — связное чтение
    result = _finalize(" ".join(sentences[i] for i in chosen))
    if len(result) > budget:  # редкий случай: завершающая точка вышла за бюджет
        result = _fallback_cut(result, budget)
    return result
