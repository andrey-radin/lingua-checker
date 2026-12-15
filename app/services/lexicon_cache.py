"""Процессный кэш лексикона и справочников.

Перечитывается из БД один раз; инвалидируется при изменении справочников
(TЗ, исключения, загрузка словарей). Для локального инструмента достаточно.
"""
import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.lexicon import Lexicon, load_lexicon
from app.services import references

logger = logging.getLogger(__name__)

_lexicon: Lexicon | None = None
_load_lock = asyncio.Lock()


async def get_lexicon(session: AsyncSession) -> Lexicon:
    global _lexicon
    if _lexicon is None or _lexicon.total_words == 0:
        async with _load_lock:
            if _lexicon is None or _lexicon.total_words == 0:
                _lexicon = await load_lexicon(session)
    await references.load_references(session)
    return _lexicon


async def reload_lexicon(session: AsyncSession) -> Lexicon:
    global _lexicon
    async with _load_lock:
        _lexicon = await load_lexicon(session)
    logger.info("lexicon reloaded: %d forms", _lexicon.total_words)
    return _lexicon


def invalidate() -> None:
    references.invalidate()
