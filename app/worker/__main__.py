"""Воркер фоновых задач: поллит SQLite-очередь jobs и исполняет их.

Запуск: python -m app.worker
Держит в памяти лексикон и справочники — перечитывает при изменении БД.
"""
import asyncio
import logging
import signal
import sys

from sqlalchemy import select

from app.analysis.lexicon import Lexicon, load_lexicon
from app.config import settings
from app.db import SessionLocal, init_db
from app.jobs import claim_next, finish_job
from app.models import Job, Scan
from app.scraper.site_scan import run_site_scan
from app.services import references

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("worker")

POLL_INTERVAL_S = 2.0
REFRESH_INTERVAL_S = 30.0  # периодическое обновление справочников


async def _dispatch(job: Job, lexicon: Lexicon) -> str:
    if job.type == "scan_site":
        scan_id = job.payload.get("scan_id")
        if not scan_id:
            return "failed"
        status = await run_site_scan(scan_id, job.id, lexicon)
        return status
    logger.error("unknown job type: %s", job.type)
    return "failed"


async def main() -> None:
    await init_db()

    async with SessionLocal() as s:
        lexicon = await load_lexicon(s)
        await references.load_references(s)

    logger.info("worker started, polling jobs every %.1fs", POLL_INTERVAL_S)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:
            pass  # Windows

    last_refresh = asyncio.get_running_loop().time()
    while not stop.is_set():
        try:
            async with SessionLocal() as s:
                job = await claim_next(s)
                await s.commit()

            now = asyncio.get_running_loop().time()
            if now - last_refresh >= REFRESH_INTERVAL_S:
                async with SessionLocal() as s:
                    await references.load_references(s, force=True)
                last_refresh = now

            if job is None:
                try:
                    await asyncio.wait_for(stop.wait(), timeout=POLL_INTERVAL_S)
                except asyncio.TimeoutError:
                    pass
                continue

            logger.info("job %s (%s) started", job.id, job.type)
            try:
                final = await _dispatch(job, lexicon)
                async with SessionLocal() as s:
                    await finish_job(s, job.id, "completed" if final == "completed" else final)
                    await s.commit()
                logger.info("job %s finished: %s", job.id, final)
            except Exception as e:
                logger.exception("job %s failed: %s", job.id, e)
                async with SessionLocal() as s:
                    await finish_job(s, job.id, "failed", error=str(e))
                    await s.commit()
        except Exception as e:
            logger.exception("worker loop error: %s", e)
            await asyncio.sleep(POLL_INTERVAL_S)

    logger.info("worker stopped")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
