"""Движок лингвистических правил lingua-checker.

Юридическая рамка (актуально на 12.2026):
- ст. 10.1 Закона РФ «О защите прав потребителей» (в силе с 01.03.2026,
  введена ФЗ №168-ФЗ): информация для публичного ознакомления потребителей
  размещается на русском языке; иноязычная версия допустима при идентичности.
- ст. 5 ч. 5 п. 1 ФЗ «О рекламе» (38-ФЗ): в рекламе не допускаются
  иностранные слова и выражения, искажающие смысл информации.
- ФЗ №53-ФЗ «О государственном языке РФ»: русский — обязательный язык
  информирования.
- Исключения: товарные знаки, фирменные наименования, термины из
  нормативных словарей.

Движок выдаёт находки с типом, уверенностью и ссылкой на норму.
"""
import html
import logging
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from app.analysis.lexicon import Lexicon
from app.analysis.tokenizer import tokenize

logger = logging.getLogger(__name__)

# --- Нормы права для привязки находок ---------------------------------------
NORM_CONSUMER_INFO = "ст. 10.1 Закона о защите прав потребителей"
NORM_ADVERTISING = "ст. 5 ч. 5 ФЗ «О рекламе» (38-ФЗ)"
NORM_STATE_LANG = "ФЗ №53-ФЗ «О государственном языке РФ»"

# --- Статические исключения: сокращения, технические термины ----------------
_STATIC_EXCEPTIONS = {
    # канцелярские сокращения
    "обл", "респ", "ул", "д", "г", "стр", "оф", "кв", "т", "тел",
    "ао", "ооо", "пао", "зао", "тм", "ип", "инн", "кпп", "огрн",
    "руб", "коп",
    # техническое
    "email", "e-mail", "info", "www", "http", "https", "html", "css", "js",
    "api", "url", "pdf", "jpg", "jpeg", "png", "gif", "svg", "webp",
    "json", "xml", "ajax", "cdn", "ssl", "tls", "dns", "ftp",
    "cookie", "cookies", "browser", "online", "offline",
    # оргструктуры/IT-жаргон, устоявшийся в русском
    "site", "website", "web", "internet", "smart", "shop", "store",
    "marketing", "manager", "office", "premium", "standard", "basic",
    "mini", "maxi", "super", "hyper", "ultra", "mega",
    # валюты и языковые метки
    "usd", "eur", "cny", "rub", "gbp", "jpy", "kzt", "byn", "amd",
    "azn", "kgs", "uzs", "tjs", "mnt", "en", "ru",
}

# Кириллические англицизмы: характерные суффиксы и корни.
# Используется только для понижения/повышения confidence, не как вердикт.
# Для слов, известных pymorphy, проверяем только строгие суффиксы —
# корни («сайт», «бизнес») дают слишком много ложных срабатываний.
_ANGLO_SUFFIXES = [
    r"стайл$", r"шоп$", r"стор$", r"хаб$", r"плей$", r"бук$", r"каст$",
    r"фуд$", r"фит$", r"чат$", r"бокс$", r"мол$", r"ворк$", r"ток$",
    r"кей$", r"сет$",
]
_ANGLO_ROOTS = [
    "лайф", "маркет", "менедж", "бренд", "тренд", "хайп", "дедлайн",
    "кейс", "релиз", "апдейт", "фейк", "оффер", "профит",
    "стартап", "юзер", "контент", "холдинг", "бизнес", "дизайн",
    "онлайн", "оффлайн", "принтер", "монитор", "сайт", "блог",
]

# Полностью освоенные заимствования: есть в «Словаре иностранных слов»,
# но в массовом употреблении не считаются нарушением.
_ASSIMILATED = {
    "сайт", "бизнес", "менеджер", "дизайн", "онлайн", "оффлайн",
    "маркетинг", "тренд", "кейс", "рейтинг", "супер", "гипер",
    "маркет", "бренд", "контент", "холдинг", "юзер", "стартап",
    "принтер", "монитор", "блог", "кофе", "кафе", "кино", "радио",
    "телефон", "компьютер", "факс", "мультфильм",
}

_ROMAN_RE = re.compile(r"^[IVXLCDM]+$", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
_URL_RE = re.compile(
    r"https?://[^\s]+|www\.[^\s]+|[a-zA-Z0-9-]+\.(?:ru|com|net|org|io|рф)\b[^\s]*",
    re.IGNORECASE,
)
_MIXED_DIGIT_RE = re.compile(r"[а-яА-ЯёЁa-zA-Z][0-9]|[0-9][а-яА-ЯёЁa-zA-Z]")


@dataclass
class Finding:
    word: str
    normal_form: str
    violation_type: str  # foreign_word | cyrillic_loanspelling | unrecognized_word | possible_trademark
    confidence: float   # 0..1
    norm_ref: str | None
    context: str
    position: int


def _technical_parts(text: str) -> set[str]:
    """Буквенные компоненты email/URL — не должны давать находок."""
    parts: set[str] = set()
    for m in re.findall(
        rf"{_EMAIL_RE.pattern}|{_URL_RE.pattern}", text, flags=re.IGNORECASE
    ):
        for p in re.findall(r"[a-zA-Zа-яА-ЯёЁ0-9]+", m):
            if len(p) > 1:
                parts.add(p.lower())
    return parts


def _is_anglicism_cyrillic(word: str, strict: bool = False) -> bool:
    w = word.lower()
    if len(w) < 4:
        return False
    # «-естор/-истор» — русские слова на -тор (инвестор, транзистор),
    # а не заимствованный «-стор» (шопстор, фудстор).
    suffix_hit = any(
        re.search(s, w) for s in _ANGLO_SUFFIXES
        if not (s == r"стор$" and re.search(r"[аеёиоуыэюя]стор$", w))
    )
    if strict:
        return suffix_hit
    return suffix_hit or any(r in w for r in _ANGLO_ROOTS)


def _is_roman_numeral(word: str) -> bool:
    return bool(_ROMAN_RE.match(word))


def _context_around(text: str, start: int, end: int, radius: int = 60) -> str:
    s = max(0, start - radius)
    e = min(len(text), end + radius)
    return re.sub(r"\s+", " ", text[s:e]).strip()


def analyze_text(
    text: str,
    lexicon: Lexicon,
    exceptions: set[str] | None = None,
    trademarks: set[str] | None = None,
) -> list[Finding]:
    """Анализ текста -> список находок."""
    exceptions = exceptions or set()
    trademarks = trademarks or set()

    # Позиции токенов считаются по unescape-версии текста
    text = html.unescape(text)
    tech = _technical_parts(text)
    findings: list[Finding] = []

    for tok in tokenize(text):
        raw = tok["raw_text"]
        nf = tok["normal_form"].lower()
        lang = tok["language_hint"]
        if lang == "other":
            continue

        # --- исключения ---
        if nf in _STATIC_EXCEPTIONS or nf in exceptions or nf in tech:
            continue
        if nf in trademarks:
            continue
        if _is_roman_numeral(raw):
            continue
        if _MIXED_DIGIT_RE.search(raw):
            continue
        if re.search(r"[^а-яА-ЯёЁa-zA-Z0-9\-]", raw):
            continue
        # одиночные буквы: кириллица — инициалы/сокращения; латиница — переменные
        if len(raw) == 1:
            continue

        in_lexicon = lexicon.contains(nf)
        in_foreign_dict = lexicon.is_foreign_word(nf)

        # --- кириллица ---
        if lang == "ru":
            if (
                in_foreign_dict
                and nf not in _ASSIMILATED
                and _is_anglicism_cyrillic(nf)
            ):
                # Есть в «Словаре иностранных слов» И выглядит как заимствование —
                # подтверждённый англицизм (традиция/музей не флагаем: корней нет).
                findings.append(
                    Finding(
                        word=raw,
                        normal_form=nf,
                        violation_type="cyrillic_loanspelling",
                        confidence=0.55,
                        norm_ref=NORM_STATE_LANG,
                        context=_context_around(text, tok["start"], tok["end"]),
                        position=tok["start"],
                    )
                )
                continue
            if in_lexicon:
                continue
            # Имя собственное с заглавной — не нарушение
            if raw[0].isupper():
                continue
            if tok["is_known"]:
                # Слово известно pymorphy, но нет в нормативных словарях.
                # Англицизмы — кандидат на проверку (низкая уверенность).
                if _is_anglicism_cyrillic(nf, strict=True):
                    findings.append(
                        Finding(
                            word=raw,
                            normal_form=nf,
                            violation_type="cyrillic_loanspelling",
                            confidence=0.35,
                            norm_ref=NORM_STATE_LANG,
                            context=_context_around(text, tok["start"], tok["end"]),
                            position=tok["start"],
                        )
                    )
                continue
            # Неизвестное pymorphy слово
            is_anglo = _is_anglicism_cyrillic(nf)
            findings.append(
                Finding(
                    word=raw,
                    normal_form=nf,
                    violation_type="cyrillic_loanspelling" if is_anglo else "unrecognized_word",
                    confidence=0.5 if is_anglo else 0.2,
                    norm_ref=NORM_STATE_LANG if is_anglo else None,
                    context=_context_around(text, tok["start"], tok["end"]),
                    position=tok["start"],
                )
            )
            continue

        # --- латиница ---
        if in_foreign_dict:
            findings.append(
                Finding(
                    word=raw,
                    normal_form=nf,
                    violation_type="foreign_word",
                    confidence=0.8,
                    norm_ref=f"{NORM_CONSUMER_INFO}; {NORM_ADVERTISING}",
                    context=_context_around(text, tok["start"], tok["end"]),
                    position=tok["start"],
                )
            )
            continue
        if in_lexicon:
            continue
        ctx = _context_around(text, tok["start"], tok["end"])
        if raw[0].isupper():
            # Похоже на имя собственное/бренд — информационно, не нарушение
            findings.append(
                Finding(
                    word=raw,
                    normal_form=nf,
                    violation_type="possible_trademark",
                    confidence=0.2,
                    norm_ref=None,
                    context=ctx,
                    position=tok["start"],
                )
            )
        else:
            findings.append(
                Finding(
                    word=raw,
                    normal_form=nf,
                    violation_type="foreign_word",
                    confidence=0.6,
                    norm_ref=f"{NORM_CONSUMER_INFO}; {NORM_ADVERTISING}",
                    context=ctx,
                    position=tok["start"],
                )
            )

    return findings


def group_findings(findings: list[Finding]) -> list[dict]:
    """Группировка (normal_form, violation_type) -> count + примеры контекстов.
    Для таблицы отчёта — вместо тысячи строк."""
    groups: dict[tuple[str, str], dict] = {}
    for f in findings:
        key = (f.normal_form, f.violation_type)
        g = groups.setdefault(
            key,
            {
                "word": f.word,
                "normal_form": f.normal_form,
                "violation_type": f.violation_type,
                "confidence": f.confidence,
                "norm_ref": f.norm_ref,
                "count": 0,
                "contexts": [],
            },
        )
        g["count"] += 1
        if len(g["contexts"]) < 3 and f.context:
            g["contexts"].append(f.context)
    return sorted(groups.values(), key=lambda g: -g["count"])
