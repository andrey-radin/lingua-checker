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
    TrademarkIn,
    TrademarkOut,
)
from app.services.lexicon_cache import invalidate, reload_lexicon
from app.analysis.lexicon import Lexicon  # noqa: F401  (для аннотаций)

logger = logging.getLogger(__name__)
router = APIRouter()

import pymorphy3

_morph = pymorphy3.MorphAnalyzer()


def _normalize(word: str) -> str:
    parsed = _morph.parse(word)
    return parsed[0].normal_form if parsed else word.lower()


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
    exc = GlobalException(id=str(uuid.uuid4()), word=body.word.lower().strip())
    db.add(exc)
    await db.commit()
    invalidate()
    return ExceptionOut.model_validate(exc)


@router.delete("/exceptions/{exc_id}", status_code=204)
async def delete_exception(exc_id: str, db: AsyncSession = Depends(get_db)) -> None:
    await db.execute(delete(GlobalException).where(GlobalException.id == exc_id))
    await db.commit()
    invalidate()
