"""Загрузка нормативного лексикона в память.

Лексикон — единый источник «правомерных» слов: официальные словари
(орфографический, толковый, словарь иностранных слов и др. по распоряжениям
Правительства РФ №1102-р, №757-р, №1406-р).

Структура в памяти:
    _entries[normal_form] -> {"sources": set[str], "is_foreign": bool}
"""
import logging
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LexiconEntry

logger = logging.getLogger(__name__)


@dataclass
class Lexicon:
    """Снимок лексикона. Неизменяемый — перезагружается целиком."""

    entries: dict[str, dict] = field(default_factory=dict)
    foreign_forms: set[str] = field(default_factory=set)
    total_words: int = 0

    def reload_from(self, rows: list[LexiconEntry]) -> None:
        entries: dict[str, dict] = {}
        foreign: set[str] = set()
        for row in rows:
            nf = row.normal_form.lower()
            slot = entries.setdefault(nf, {"sources": set(), "is_foreign": False})
            slot["sources"].add(row.source_dict)
            if row.is_foreign:
                slot["is_foreign"] = True
                foreign.add(nf)
            entries[nf]["sources"].add(row.source_dict)
        self.entries = entries
        self.foreign_forms = foreign
        self.total_words = len(entries)

    def contains(self, normal_form: str) -> bool:
        return normal_form.lower() in self.entries

    def is_foreign_word(self, normal_form: str) -> bool:
        slot = self.entries.get(normal_form.lower())
        return bool(slot and slot["is_foreign"])


async def load_lexicon(session: AsyncSession) -> Lexicon:
    """Полная загрузка lexicon в память (десятки тысяч записей — мгновенно)."""
    rows = (await session.execute(select(LexiconEntry))).scalars().all()
    lex = Lexicon()
    lex.reload_from(list(rows))
    logger.info("Lexicon loaded: %d normal forms", lex.total_words)
    return lex
