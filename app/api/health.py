"""Healthcheck и агрегированная статистика для дашборда."""
import logging

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import DictionaryMeta, LexiconEntry, Page, Scan, Violation
from app.schemas import StatsOut, TopFinding
from app.services.lexicon_cache import get_lexicon

logger = logging.getLogger(__name__)
router = APIRouter()

_ACTIVE = ("queued", "running", "paused", "pause_requested", "stop_requested")


@router.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@router.get("/stats", response_model=StatsOut)
async def stats(db: AsyncSession = Depends(get_db)) -> StatsOut:
    scans_total = (await db.execute(select(func.count(Scan.id)))).scalar_one()
    scans_active = (
        await db.execute(
            select(func.count(Scan.id)).where(Scan.status.in_(_ACTIVE))
        )
    ).scalar_one()
    pages_total = (await db.execute(select(func.count(Page.id)))).scalar_one()
    violations_total = (
        await db.execute(select(func.count(Violation.id)))
    ).scalar_one()
    chars_analyzed = (
        await db.execute(select(func.coalesce(func.sum(Page.text_length), 0)).where(Page.status == "ok"))
    ).scalar_one()
    dicts_total = (
        await db.execute(select(func.count(DictionaryMeta.id)))
    ).scalar_one()

    top_rows = (
        await db.execute(
            select(
                Violation.normal_form,
                Violation.violation_type,
                Violation.word,
                func.count().label("cnt"),
                func.count(func.distinct(Violation.scan_id)).label("scans"),
            )
            .group_by(Violation.normal_form, Violation.violation_type, Violation.word)
            .order_by(func.count().desc())
            .limit(8)
        )
    ).all()

    lex = await get_lexicon(db)
    return StatsOut(
        scans_total=scans_total,
        scans_active=scans_active,
        pages_total=pages_total,
        violations_total=violations_total,
        chars_analyzed=int(chars_analyzed or 0),
        dictionaries_total=dicts_total,
        lexicon_total=lex.total_words,
        top_findings=[
            TopFinding(
                word=r.word,
                normal_form=r.normal_form,
                violation_type=r.violation_type,
                count=r.cnt,
                scans=r.scans,
            )
            for r in top_rows
        ],
    )
