"""FastAPI-приложение lingua-checker."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import dictionaries, health, references, scans, texts
from app.config import settings
from app.db import init_db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    logger.info("lingua-checker API started")
    yield


app = FastAPI(title="LinguaChecker API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api/v1")
app.include_router(scans.router, prefix="/api/v1")
app.include_router(texts.router, prefix="/api/v1")
app.include_router(references.router, prefix="/api/v1/references")
app.include_router(dictionaries.router, prefix="/api/v1")


# --- Статика собранного фронтенда -------------------------------------------
_dist = settings.frontend_dist
if _dist.exists():
    assets = _dist / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        # API не перехватываем
        if full_path.startswith("api/"):
            from fastapi import HTTPException
            raise HTTPException(status_code=404)
        root = _dist.resolve()
        candidate = (root / full_path).resolve()
        # Защита от path traversal: отдаём файлы только изнутри dist
        try:
            candidate.relative_to(root)
        except ValueError:
            return FileResponse(_dist / "index.html")
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_dist / "index.html")
