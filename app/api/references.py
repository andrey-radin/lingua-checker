"""Товарные знаки и глобальные исключения."""
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import GlobalException, Trademark
from app.schemas import (
    DictionariesResponse,
    DictionaryInfo,
    ExceptionIn,
    ExceptionOut,
    ExceptionsBulkIn,
    ExceptionsBulkOut,
    TrademarkIn,
    TrademarkOut,
)
from app.services.lexicon_cache import invalidate, reload_lexicon
from app.services.references import clean_words, normalize_word
from app.analysis.lexicon import Lexicon  # noqa: F401  (для аннотаций)

logger = logging.getLogger(__name__)
router = APIRouter()


def _normalize(word: str) -> str:
    return normalize_word(word)


# --- Товарные знаки ---------------------------------------------------------
@router.get("/trademarks", response_model=list[TrademarkOut])
async def list_trademarks(db: AsyncSession = Depends(get_db)) -> list[TrademarkOut]:
    rows = (await db.execute(select(Trademark).order_by(Trademark.word))).scalars().all()
    return [TrademarkOut.model_validate(r) for r in rows]


@router.post("/trademarks", response_model=TrademarkOut, status_code=201)
async def add_trademark(
    body: TrademarkIn, db: AsyncSession = Depends(get_db)
) -> TrademarkOut:
    tm = Trademark(id=str(uuid.uuid4()), word=body.word, normal_form=_normalize(body.word), note=body.note)
    db.add(tm)
    await db.commit()
    invalidate()
    return TrademarkOut.model_validate(tm)


@router.delete("/trademarks/{tm_id}", status_code=204)
async def delete_trademark(tm_id: str, db: AsyncSession = Depends(get_db)) -> None:
    await db.execute(delete(Trademark).where(Trademark.id == tm_id))
    await db.commit()
    invalidate()


# --- Глобальные исключения ---------------------------------------------------
@router.get("/exceptions", response_model=list[ExceptionOut])
async def list_exceptions(db: AsyncSession = Depends(get_db)) -> list[ExceptionOut]:
    rows = (await db.execute(select(GlobalException).order_by(GlobalException.word))).scalars().all()
    return [ExceptionOut.model_validate(r) for r in rows]


@router.post("/exceptions", response_model=ExceptionOut, status_code=201)
async def add_exception(
    body: ExceptionIn, db: AsyncSession = Depends(get_db)
) -> ExceptionOut:
    word = _normalize(body.word)
    if not word:
        raise HTTPException(status_code=422, detail="Пустое слово")
    existing = {
        normalize_word(w)
        for w in (await db.execute(select(GlobalException.word))).scalars().all()
    }
    if word in existing:
        raise HTTPException(status_code=409, detail=f"«{word}» уже в исключениях")
    exc = GlobalException(id=str(uuid.uuid4()), word=word)
    db.add(exc)
    await db.commit()
    invalidate()
    return ExceptionOut.model_validate(exc)


@router.post("/exceptions/bulk", response_model=ExceptionsBulkOut)
async def add_exceptions_bulk(
    body: ExceptionsBulkIn, db: AsyncSession = Depends(get_db)
) -> ExceptionsBulkOut:
    """Массовый импорт: список слов (по одному на строку или через запятую
    разбирается на фронте). Нормальные формы дедуплицируются."""
    words = clean_words(body.words)
    if not words:
        raise HTTPException(status_code=422, detail="Нет валидных слов в списке")

    existing = {
        normalize_word(w)
        for w in (await db.execute(select(GlobalException.word))).scalars().all()
    }
    to_add = [w for w in words if w not in existing]
    skipped = len(words) - len(to_add)

    db.add_all(
        GlobalException(id=str(uuid.uuid4()), word=w) for w in to_add
    )
    await db.commit()
    invalidate()
    logger.info("bulk exceptions: +%d, skipped %d", len(to_add), skipped)
    return ExceptionsBulkOut(added=len(to_add), skipped=skipped)


@router.delete("/exceptions/{exc_id}", status_code=204)
async def delete_exception(exc_id: str, db: AsyncSession = Depends(get_db)) -> None:
    await db.execute(delete(GlobalException).where(GlobalException.id == exc_id))
    await db.commit()
    invalidate()
