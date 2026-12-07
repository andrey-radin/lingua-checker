"""Справочные данные для анализа: глобальные исключения и товарные знаки.

Загружаются в память один раз на процесс; инвалидируются явно.
Исключения сравниваются с нормальными формами токенов — при загрузке
каждое слово прогоняется через pymorphy, чтобы «checkouts» ловило «checkout».
"""
import logging
import re

import pymorphy3
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import GlobalException, Trademark

logger = logging.getLogger(__name__)

_morph = pymorphy3.MorphAnalyzer()

_cache: dict[str, set[str]] = {"exceptions": set(), "trademarks": set()}
_loaded = False


def normalize_word(word: str) -> str:
    """Нормальная форма слова для сравнения с токенами движка."""
    w = word.strip().lower()
    if not w:
        return ""
    try:
        parsed = _morph.parse(w)
        return parsed[0].normal_form if parsed else w
    except Exception:
        return w


def clean_words(words: list[str], limit: int = 5000) -> list[str]:
    """Очистка списка для bulk-импорта: trim, нормальная форма, дедуп."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in words[:limit]:
        s = raw.strip()
        # длину проверяем и до, и после нормализации: pymorphy может
        # свернуть «аааа…» в «а», а однобуквенные исключения бесполезны
        if not s or len(s) > 100:
            continue
        w = normalize_word(s)
        # только «чистые» словоформы: движок матчит nf целиком,
        # «bad!!!» никогда не совпадёт с токеном «bad»
        if not w or len(w) > 100 or len(w) < 2 or not re.fullmatch(r"[0-9a-zа-яё_\-]+", w):
            continue
        if w in seen:
            continue
        seen.add(w)
        out.append(w)
    return out


async def load_references(session: AsyncSession, force: bool = False) -> None:
    global _loaded
    if _loaded and not force:
        return
    exc = (
        await session.execute(select(GlobalException.word))
    ).scalars().all()
    tm = (
        await session.execute(select(Trademark.normal_form))
    ).scalars().all()
    _cache["exceptions"] = {normalize_word(w) for w in exc if w}
    _cache["trademarks"] = {w.lower() for w in tm}
    _loaded = True
    logger.info(
        "References loaded: %d exceptions, %d trademarks",
        len(_cache["exceptions"]),
        len(_cache["trademarks"]),
    )


def get_exceptions() -> set[str]:
    return _cache["exceptions"]


def get_trademarks() -> set[str]:
    return _cache["trademarks"]


def invalidate() -> None:
    global _loaded
    _loaded = False
