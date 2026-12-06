"""Справочные данные для анализа: глобальные исключения и товарные знаки.

Загружаются в память один раз на процесс; инвалидируются явно.
"""
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import GlobalException, Trademark

logger = logging.getLogger(__name__)

_cache: dict[str, set[str]] = {"exceptions": set(), "trademarks": set()}
_loaded = False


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
    _cache["exceptions"] = {w.lower() for w in exc}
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
