"""Токенизация и морфологический анализ русского текста."""
import html
import re
from functools import lru_cache
from typing import TypedDict

import pymorphy3

_morph = pymorphy3.MorphAnalyzer()

# Слово: буквы/цифры любой письменности, дефис внутри. Апострофы/подчёркивания
# не включаем — это обычно технические строки.
_WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9]+(?:-[A-Za-zА-Яа-яЁё0-9]+)*", re.UNICODE)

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
    has_cyrillic = bool(_CYRILLIC_RE.search(word))
    has_latin = any(ch.isascii() and ch.isalpha() for ch in word)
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


def tokenize(text: str) -> list[Token]:
    """Текст -> список токенов с леммами."""
    text = html.unescape(text)
    tokens: list[Token] = []
    for match in _WORD_RE.finditer(text):
        raw = match.group()
        start, end = match.start(), match.end()
        lang = detect_language(raw)
        if lang == "ru":
            parsed = _parse_cached(raw)
            best = parsed[0] if parsed else None
            tokens.append(
                Token(
                    raw_text=raw,
                    normal_form=best.normal_form if best else raw.lower(),
                    part_of_speech=_pos_to_str(best.tag.POS if best else None),
                    language_hint=lang,
                    is_known=bool(best and best.is_known),
                    start=start,
                    end=end,
                )
            )
        else:
            tokens.append(
                Token(
                    raw_text=raw,
                    normal_form=raw.lower(),
                    part_of_speech="OTHER",
                    language_hint=lang,
                    is_known=False,
                    start=start,
                    end=end,
                )
            )
    return tokens
