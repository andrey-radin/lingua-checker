"""Токенизация и морфологический анализ русского текста."""
import html
import re
from functools import lru_cache
from typing import TypedDict
from unicodedata import normalize

import pymorphy3

_morph = pymorphy3.MorphAnalyzer()

# Базовая и расширенная латиница, в том числе до нормализации NFC.
_LATIN = "A-Za-zÀ-ÖØ-öø-ɏḀ-ỿ"
_LATIN_RE = re.compile(f"[{_LATIN}]")
_BASE = f"{_LATIN}А-Яа-яЁё0-9"
_PART = rf"[{_BASE}][{_BASE}\u0300-\u036f]*"
_WORD_RE = re.compile(rf"{_PART}(?:(?:[-‑‐]|(?<=[{_LATIN}])['’](?=[{_LATIN}])){_PART})*")
_ENTITY = re.compile(r"&(?:#\d+|#[xX][\da-fA-F]+|[A-Za-z]+);")

_CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")


class Token(TypedDict):
    raw_text: str
    normal_form: str
    part_of_speech: str
    language_hint: str  # ru / en / other
    is_known: bool      # pymorphy распознал слово
    start: int          # позиция в исходном тексте
    end: int


@lru_cache(maxsize=50_000)
def _parse_cached(word: str):
    return _morph.parse(word)


def detect_language(word: str) -> str:
    # В названиях вроде «Сola» начальная буква кириллическая.
    if re.fullmatch(r'[АВСЕНКМОРТХ][a-zA-Z]{2,}', word):
        return 'en'
    has_cyrillic = bool(_CYRILLIC_RE.search(word))
    has_latin = bool(_LATIN_RE.search(word))
    if has_cyrillic:
        return "ru"
    if has_latin:
        return "en"
    return "other"


def _pos_to_str(tag_pos: str | None) -> str:
    return {
        "NOUN": "NOUN",
        "VERB": "VERB",
        "INFN": "VERB",
        "ADJF": "ADJ",
        "ADJS": "ADJ",
        "ADVB": "ADV",
    }.get(tag_pos or "", "OTHER")


def _known(word: str) -> bool:
    return any(p.is_known for p in _parse_cached(word))


def _derived(word: str, lemma: str) -> bool:
    if lemma.endswith("оводство") and _known(lemma.removesuffix("оводство")):
        return True
    if word.startswith("по-") and word.endswith(("ски", "цки")):
        return _known(word[3:] + "й")
    return "-" in word and all(_known(part) for part in word.split("-"))


def tokenize(text: str) -> list[Token]:
    """Текст -> список токенов с леммами."""
    # Сущности-разделители маскируем без сдвига последующих позиций.
    masked = _ENTITY.sub(lambda m: " " * len(m[0]) if html.unescape(m[0]) != m[0] else m[0], text)
    tokens: list[Token] = []
    for match in _WORD_RE.finditer(masked):
        raw = match.group()
        word = normalize("NFC", raw).replace("‑", "-").replace("‐", "-")
        start, end = match.start(), match.end()
        lang = detect_language(word)
        if lang == "ru":
            parsed = _parse_cached(word)
            best = parsed[0] if parsed else None
            lemma = best.normal_form if best else word.lower()
            if re.fullmatch(r"крамбл(?:а|у|ом|е|ы|ов|ам|ами|ах)?", word.lower()):
                lemma = "крамбл"
            tokens.append(
                Token(
                    raw_text=raw,
                    normal_form=lemma,
                    part_of_speech=_pos_to_str(best.tag.POS if best else None),
                    language_hint=lang,
                    is_known=bool(best and best.is_known) or _derived(word.lower(), lemma),
                    start=start,
                    end=end,
                )
            )
        else:
            tokens.append(
                Token(
                    raw_text=raw,
                    normal_form=word.lower(),
                    part_of_speech="OTHER",
                    language_hint=lang,
                    is_known=False,
                    start=start,
                    end=end,
                )
            )
    return tokens
