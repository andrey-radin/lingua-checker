"""SQLite engine + async session. Единственный путь к данным."""
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=False,
    connect_args={"check_same_thread": False},
)

SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    """Создаёт таблицы, если их нет (для SQLite без Alembic на старте)."""
    from app.models import Base

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # WAL-режим для SQLite: конкурентные чтения во время записи сканов
        if settings.database_url.startswith("sqlite"):
            await conn.exec_driver_sql("PRAGMA journal_mode=WAL")
            await conn.exec_driver_sql("PRAGMA synchronous=NORMAL")
            await conn.exec_driver_sql("PRAGMA busy_timeout=5000")
    await seed_dictionaries()


OFFICIAL_DICTIONARIES = [
    ("Орфоэпический словарь", "Распоряжение Правительства РФ №1102-р от 30.04.2025"),
    ("Орфоэпический словарь (вариативная норма)", "Распоряжение Правительства РФ №1102-р от 30.04.2025"),
    ("Грамматический словарь", "Распоряжение Правительства РФ №1102-р от 30.04.2025"),
    ("Словообразовательный словарь", "Распоряжение Правительства РФ №1102-р от 30.04.2025"),
    ("Фразеологический словарь", "Распоряжение Правительства РФ №1102-р от 30.04.2025"),
    ("Словарь антонимов", "Распоряжение Правительства РФ №757-р от 06.04.2026"),
    ("Словарь паронимов", "Распоряжение Правительства РФ №757-р от 06.04.2026"),
    ("Словарь синонимов", "Распоряжение Правительства РФ №757-р от 06.04.2026"),
    ("Словарь топонимов", "Распоряжение Правительства РФ №1406-р от 08.06.2026"),
]


async def seed_dictionaries() -> None:
    """Регистрирует 9 официальных словарей (Распоряжения №1102-р, №757-р, №1406-р)."""
    from sqlalchemy import select

    from app.models import DictionaryMeta

    async with SessionLocal() as s:
        existing = (await s.execute(select(DictionaryMeta).limit(1))).scalar_one_or_none()
        if existing is not None:
            return
        for name, source in OFFICIAL_DICTIONARIES:
            s.add(DictionaryMeta(name=name, source=source))
        await s.commit()
