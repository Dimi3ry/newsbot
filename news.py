import calendar
import html
import logging
import re
from difflib import SequenceMatcher

import feedparser
import requests

logger = logging.getLogger(__name__)

DESCRIPTION_LIMIT = 2000
FEED_TIMEOUT = 15
FEED_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
}


def _p(stem: str) -> str:
    """Шаблон «слово начинается со stem» (учитывает падежи и окончания)."""
    return rf"(?<![а-яёa-z]){stem}"


def _w(word: str) -> str:
    """Шаблон «слово целиком» (для коротких аббревиатур)."""
    return rf"(?<![а-яёa-z]){word}(?![а-яёa-z])"


CATEGORY_PATTERNS = {
    "политика": [
        _p("президент"), _p("кремл"), _p("министр"), _p("госдум"),
        _p(r"законопроект"), _p(r"выбор(?:ы|ов|ам|ами|ах)"), _p("песков"),
        _p("лавров"), _p("совфед"), _p("путин"), _p("депутат"),
        _p("сенатор"), _p("губернатор"), _p("правительств"),
        _w("мид"), _w("сво"),
    ],
    "экономика": [
        _p("рубл"), _p("инфляц"), _p("бюджет"), _p("налог"),
        _p(r"курс(?:а|у|ом|е|ы|ов|ам|ами|ах)?(?![а-яё])"),
        _p(r"цен(?:а|ы|у|е|ой|ам|ами|ах)(?![а-яё])"),
        _p(r"банк(?:а|у|ом|е|и|ов|ам|ами|ах)?(?![а-яё])"),
        _p("экспорт"), _p("импорт"), _p("нефт"),
        _p(r"газ(?:а|у|ом|е|ы|ов\w*)?(?![а-яё])"),
        _p("валют"), _p("бирж"), _p("ставк"), _p("акциз"),
    ],
    "спорт": [
        _p("футбол"), _p("хокке"), _p("олимпиад"), _p("чемпион"),
        _p("матч"), _p("турнир"), _p("спорт"), _p("кубок"), _p("медал"),
    ],
    "технологии": [
        _p(r"искусственн\w+ интеллект"), _p("космос"), _p("гаджет"),
        _p("стартап"), _p("нейросет"), _p("спутник"),
        _p(r"ракет(?:а|ы|у|е|ой|ам|ами|ах|н\w*)"),
        _p("робот"), _p("технолог"),
    ],
    "происшествия": [
        _p("пожар"), _w("дтп"), _p("авари"), _p("задержа"), _p("взрыв"),
        _p("наводнен"), _p("землетрясен"), _p("погиб"), _p("убийств"),
    ],
}
CATEGORIES = CATEGORY_PATTERNS
CATEGORY_EMOJI = {
    "политика": "🏛", "экономика": "💰", "спорт": "🏅",
    "технологии": "🚀", "происшествия": "🚨", "общество": "👥",
}
DEFAULT_CATEGORY = "общество"
_CATEGORY_RES = [
    (category, [re.compile(p) for p in patterns])
    for category, patterns in CATEGORY_PATTERNS.items()
]

# Маркеры «про Россию». Текст приводится к нижнему регистру.
# География и фамилии — по началу слова (ловим падежи), короткие аббревиатуры —
# только слово целиком: «Иран» не ловится на «ран», «своих» — на «СВО».
RUSSIA_PATTERNS = [
    # География (стемы с левой границей слова)
    *[_p(x) for x in (
        "росси", "общероссийск", "москв", "кремл", "санкт-петербург", "петербург",
        "питер", "сибир", "урал", "дальневосточн", "крым", "волгоград", "чебоксар",
        "балаших", "махачкал", "ставропол", "севастопол", "симферопол", "керч",
        "нижний новгород", "великий новгород", "набережные челны", "старый оскол",
        "новосибирск", "екатеринбург", "саратов", "воронеж", "владивосток",
        "калининград", "мурманск", "архангельск", "якут", "иркутск", "хабаровск",
        "кемеров", "оренбург", "пенз", "рязан", "липецк", "магнитогорск",
        "брянск", "белгород", "сургут", "владимир", "смоленск", "волжск", "волгодонск",
        "салават", "майкоп", "армавир", "южно-сахалинск", "елец", "батайск",
        "новокуйбышевск", "нальчик", "октябрьский", "таганрог", "комсомольск-на-амуре",
        "сыктывкар", "нижнекамск", "шадринск", "анжеро-судженск", "белово",
        "новомосковск", "копейск", "хасавюрт", "междуреченск", "сарапул", "ессентуки",
        "миасс", "бирск", "тобольск", "усолье-сибирск", "славянск-на-кубани", "кинешма",
        "реутов", "железногорск", "зеленодольск", "ейск", "райчихинск", "фрязино",
        "александров", "вольск", "тихвин", "балахна", "кумертау", "урус-мартан",
        "губкин", "кстово", "железногорск-илимск", "чайковский", "георгиевск",
        "бузулук", "елабуга", "воткинск", "спасск-дальний", "кизляр", "новошахтинск",
        "пушкино", "дербент", "кунгур", "сибай", "котлас", "северск", "новоалтайск",
        "белоярск", "коркино", "трехгорный", "снежинск", "озёрск", "верхняя пышма",
        "краснотурьинск", "карпинск", "североуральск", "ивдель", "качканар", "кушва",
        "верхняя салда", "нижняя салда", "красноуральск", "верхний тагил", "нижняя тура",
        "новоуральск", "ревда", "первоуральск", "кировград", "невьянск", "верх-нейвинск",
        "верхний уфалей", "кыштым", "карабаш", "юрюзань", "златоуст", "миньяр", "бакал",
        "сатка", "байконур", "плесецк", "капустин яр", "калмык", "дагестан", "чечн",
        "татарстан", "башкортостан", "донбасс", "луганск", "донецк", "херсон", "запорож",
        "мариупол", "сахалин", "камчат", "чукот", "ямал", "кавказ", "орловск",
        "томск", "омск", "курск", "ростов", "псков", "тюмен",
    )],
    # Особые формы городов, где простой стем даёт ложные срабатывания
    _p(r"чит(?:а|е|у|ой|инск\w*)(?![а-яё])"),
    _p(r"казан(?:ь|и|ью|ск\w*)(?![а-яё])"),
    _p(r"самар(?:а|ы|е|у|ой|ск\w*)(?![а-яё])"),
    _p(r"киров(?:а|е|у|ом|ск\w*)?(?![а-яё])"),
    _p(r"уф(?:а|ы|е|у|ой)(?![а-яё])"),
    _p(r"перм(?:ь|и|ью|ск\w*)"),
    _p(r"твер(?:ь|и|ью|ск\w*)"),
    _p(r"тул(?:а|ы|е|у|ой|ьск\w*)(?![а-яё])"),
    # Персоны
    *[_p(x) for x in (
        "путин", "медведев", "мишустин", "песков", "лавров", "шойгу", "герасимов",
        "набиуллин", "силуанов", "володин", "матвиенко", "патрушев", "бортников",
        "золотов", "бастр", "краснов", "собянин", "кадыров", "минниханов", "беглов",
        "артамонов", "дюмин", "богомаз", "голубев", "бочаров", "дрозденко", "артюхов",
        "бречалов", "комарова", "куйвашев", "томенко", "махонин", "садовничий",
        "решетников", "савельев", "фрадков", "сечин", "кудрин", "греф",
    )],
    # Органы власти, компании, организации
    *[_p(x) for x in (
        "госдум", "росстат", "минфин", "минэкономразвит", "минобороны", "росгвард",
        "следственн", "генпрокуратур", "центризбирком", "сбер", "газпром",
        "роснефт", "лукойл", "норникел", "росатом", "ростех", "аэрофлот", "роскосмос",
        "сколково", "большой театр", "мариинск", "эрмитаж", "третьяков", "ленком",
        "мосфильм", "ленфильм", "росконцерт", "филармон", "бауман", "плеханов",
        "патриарх кирилл", "митрополит", "муфтий",
    )],
    # Термины, события, спорт, общие маркеры
    _p(r"совет\w* федерац"),
    _p(r"верховн\w+ суд"),
    _p(r"конституционн\w+ суд"),
    _p(r"общественн\w+ палат"),
    _p(r"сч[её]тн\w+ палат"),
    _p(r"уполномоченн\w+ по правам"),
    _p(r"един\w+ росс\w*"),
    _p(r"справедлив\w+ росс\w*"),
    _p(r"народн\w+ фронт"),
    _p(r"русск\w+ православн"),
    _p(r"русск\w+ музей"),
    _p(r"театр\w* на таганк"),
    _p(r"специальн\w+ военн"),
    _p(r"частичн\w+ мобилизац"),
    _p(r"федеральн\w+ бюджет"),
    _p(r"налогов\w+ (?:период|вычет)"),
    _p(r"един\w+ налогов\w+"),
    _p(r"сборн\w+ росс\w*"),
    _p(r"кубок росс\w*"),
    _p(r"суперкубок росс\w*"),
    _p(r"чемпионат\w* росс\w*"),
    _p(r"динамо москв"),
    _p(r"локомотив москв"),
    _p(r"крыл\w+ совет\w*"),
    _p(r"сделано в росс\w*"),
    _p(r"граждан\w+ росс\w*"),
    _p(r"жител\w+ росс\w*"),
    _p(r"по всей росс\w*"),
    _p(r"в росс\w*"),
    _p(r"на территор\w+ росс\w*"),
    _p("made in russia"),
    _p("мобилизац"), _p("санкци"), _p("контрсанкц"), _p("импортозамещен"),
    _p("нацпроект"), _p("госпрограмм"), _p("самозанят"), _p("отечественн"),
    _p("рубл"), _p("спартак"), _p("ахмат"), _p("краснодар"), _p("оренбург"),
    _p("ростов"), _p("рубин"), _p("зенит"), _p("париматч"),
    # Короткие аббревиатуры — только слово целиком
    *[_w(x) for x in (
        "сво", "рф", "цб", "мид", "фсб", "мвд", "фнс", "пфр", "сфр", "фсс", "фомс",
        "омс", "опс", "енп", "ндфл", "ндс", "енвд", "усн", "ип", "ооо", "ао", "пао",
        "онф", "кпрф", "лдпр", "парнас", "втб", "ржд", "ран", "мгу", "спбгу", "мфти",
        "вшэ", "итмо", "нгу", "кфу", "урфу", "тгу", "тпу", "двфу", "скфу", "юфу",
        "дгту", "мгту", "маи", "мэи", "мисис", "рэу", "гмии", "мхт", "рпц", "рфс",
        "рпл", "кхл", "вхл", "фнл", "пфл", "цска", "днр", "лнр", "сочи",
    )],
]
_RUSSIA_RES = [re.compile(p) for p in RUSSIA_PATTERNS]


def clean_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def categorize(title: str, description: str = "") -> str:
    text = f"{title} {description}".lower()
    best, best_score = DEFAULT_CATEGORY, 0
    for category, regexes in _CATEGORY_RES:
        score = sum(1 for rx in regexes if rx.search(text))
        if score > best_score:
            best, best_score = category, score
    return best


def extract_image(entry) -> str | None:
    thumbs = entry.get("media_thumbnail") or []
    if thumbs:
        return thumbs[0].get("url")
    for media in entry.get("media_content") or []:
        if media.get("url") and str(media.get("type", "")).startswith("image"):
            return media["url"]
    for enc in entry.get("enclosures") or []:
        if str(enc.get("type", "")).startswith("image"):
            return enc.get("href") or enc.get("url")
    for link in entry.get("links") or []:
        if link.get("rel") == "enclosure" and str(link.get("type", "")).startswith("image"):
            return link.get("href")
    content = entry.get("summary", "")
    if not content and entry.get("content"):
        content = entry["content"][0].get("value", "")
    match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', content or "")
    return match.group(1) if match else None


def find_duplicate(item: dict, history_items: list, threshold: float = 0.85,
                   check_last: int = 100) -> dict | None:
    """Возвращает запись из истории, совпавшую с новостью, либо None."""
    link = item["link"]
    for old in history_items:
        if old.get("link") == link:
            return old
    title = item["title"].lower()
    for old in history_items[-check_last:]:
        ratio = SequenceMatcher(None, title, old.get("title", "").lower()).ratio()
        if ratio >= threshold:
            return old
    return None


def is_duplicate(item: dict, history_items: list, threshold: float = 0.85,
                 check_last: int = 100) -> bool:
    return find_duplicate(item, history_items, threshold, check_last) is not None


def is_quiet_time(hour: int, start: int, end: int) -> bool:
    if start == end:
        return False
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end


def entry_timestamp(entry) -> float:
    for field in ("published_parsed", "updated_parsed"):
        value = entry.get(field)
        if value:
            try:
                return float(calendar.timegm(value))
            except (TypeError, ValueError, OverflowError):
                continue
    return 0.0


def is_russia_related(title: str, description: str = "") -> bool:
    """Проверяет, есть ли в новости хотя бы один маркер «про Россию»."""
    text = f"{title} {description}".lower()
    return any(rx.search(text) for rx in _RUSSIA_RES)


def fetch_news(feeds: list, per_feed: int = 15, timeout: int = FEED_TIMEOUT
               ) -> tuple[list[dict], dict]:
    """Возвращает (новости, статистика лент). Новости отсортированы: свежие вперёд."""
    items, stats = [], {}
    for feed_info in feeds:
        url, source = feed_info["url"], feed_info["source"]
        ok, count = False, 0
        try:
            resp = requests.get(url, timeout=timeout, headers=FEED_HEADERS)
            resp.raise_for_status()
            parsed = feedparser.parse(resp.content)
            count = len(parsed.entries)
            ok = count > 0
            for entry in parsed.entries[:per_feed]:
                link = entry.get("link")
                title = clean_html(entry.get("title", ""))
                if not link or not title:
                    continue
                raw_desc = entry.get("summary", entry.get("description", ""))
                description = clean_html(raw_desc)[:DESCRIPTION_LIMIT]
                items.append({
                    "source": source,
                    "title": title,
                    "description": description,
                    "link": link,
                    "image": extract_image(entry),
                    "category": categorize(title, description),
                    "published": entry_timestamp(entry),
                })
        except Exception as e:
            logger.error("Ошибка парсинга %s: %s", url, e)
        stats[url] = {"ok": ok, "count": count, "source": source}
    items.sort(key=lambda x: x.get("published", 0.0), reverse=True)
    return items, stats
