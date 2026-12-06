"""Справочник нормативных словарей."""
import logging

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import DictionaryMeta, LexiconEntry
from app.schemas import DictionariesResponse, DictionaryInfo
from app.services.lexicon_cache import get_lexicon, reload_lexicon

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/dictionaries", response_model=DictionariesResponse)
async def list_dictionaries(db: AsyncSession = Depends(get_db)) -> DictionariesResponse:
    rows = (
        await db.execute(select(DictionaryMeta).order_by(DictionaryMeta.name))
    ).scalars().all()
    lex = await get_lexicon(db)
    return DictionariesResponse(
        dictionaries=[DictionaryInfo.model_validate(r) for r in rows],
        lexicon_total=lex.total_words,
    )


@router.post("/dictionaries/reload")
async def reload_dictionaries(db: AsyncSession = Depends(get_db)) -> dict:
    lex = await reload_lexicon(db)
    return {"status": "reloaded", "lexicon_total": lex.total_words}
