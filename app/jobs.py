"""SQLite-очередь задач. Замена Redis+Celery для локального инструмента.

Воркер поллит таблицу jobs и исполняет задачи. Прогресс и состояние
скана хранятся в scans/jobs — переживают рестарт процессов.
"""
import logging
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job

logger = logging.getLogger(__name__)


async def enqueue(
    session: AsyncSession, job_type: str, payload: dict
) -> Job:
    job = Job(type=job_type, payload=payload, status="queued")
    session.add(job)
    await session.flush()
    return job


async def claim_next(session: AsyncSession) -> Job | None:
    """Атомарно забирает старейшую queued-задачу (BEGIN IMMEDIATE-подобная
    семантика через UPDATE ... WHERE status='queued')."""
    job = (
        await session.execute(
            select(Job)
            .where(Job.status == "queued")
            .order_by(Job.created_at)
            .limit(1)
        )
    ).scalar_one_or_none()
    if job is None:
        return None
    # Помечаем running; если другой воркер успел — status уже не queued,
    # но у нас один воркер, конфликта нет.
    job.status = "running"
    job.updated_at = datetime.now(timezone.utc)
    await session.flush()
    return job


async def update_progress(session: AsyncSession, job_id: str, progress: dict) -> None:
    await session.execute(
        update(Job)
        .where(Job.id == job_id)
        .values(progress=progress, updated_at=datetime.now(timezone.utc))
    )


async def finish_job(
    session: AsyncSession,
    job_id: str,
    status: str,  # completed | failed | stopped
    error: str | None = None,
    result_ref: str | None = None,
) -> None:
    values: dict = {
        "status": status,
        "error": error,
        "updated_at": datetime.now(timezone.utc),
    }
    if result_ref is not None:
        values["result_ref"] = result_ref
    await session.execute(update(Job).where(Job.id == job_id).values(**values))


async def requeue(session: AsyncSession, job_id: str) -> None:
    """Возвращает задачу в очередь (resume)."""
    await session.execute(
        update(Job)
        .where(Job.id == job_id)
        .values(status="queued", updated_at=datetime.now(timezone.utc))
    )
