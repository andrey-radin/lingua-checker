"""Проверка текста и файлов."""
import logging

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.schemas import (
    CheckTextRequest,
    CheckTextResponse,
    TextFindingOut,
)
from app.analysis.lexicon import Lexicon
from app.config import settings
from app.services.lexicon_cache import get_lexicon as _get_lexicon
from app.services.text_check import check_text, extract_text_from_file

logger = logging.getLogger(__name__)
router = APIRouter()

ALLOWED_EXTENSIONS = {"txt", "docx", "pdf"}


async def get_lexicon(session: AsyncSession = Depends(get_db)) -> Lexicon:
    return await _get_lexicon(session)


def _to_response(findings, total: int, text: str) -> CheckTextResponse:
    return CheckTextResponse(
        findings=[
            TextFindingOut(
                word=f.word,
                normal_form=f.normal_form,
                violation_type=f.violation_type,
                confidence=round(f.confidence, 3),
                norm_ref=f.norm_ref,
                context=f.context,
                start=f.position,
                end=f.position + len(f.word),
            )
            for f in findings
        ],
        total_tokens=total,
        findings_count=len(findings),
        text=text,
    )


@router.post("/check_text", response_model=CheckTextResponse)
async def check_text_endpoint(
    body: CheckTextRequest,
    lexicon: Lexicon = Depends(get_lexicon),
) -> CheckTextResponse:
    findings, total = await check_text(body.text, lexicon)
    return _to_response(findings, total, body.text)


@router.post("/check_text/upload", response_model=CheckTextResponse)
async def check_text_upload(
    file: UploadFile = File(...),
    lexicon: Lexicon = Depends(get_lexicon),
) -> CheckTextResponse:
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Неподдерживаемый формат. Разрешены: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )
    content = await file.read()
    max_bytes = settings.max_file_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"Файл превышает {settings.max_file_size_mb} МБ")
    try:
        text = extract_text_from_file(content, file.filename or "file")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not text.strip():
        raise HTTPException(status_code=422, detail="Не удалось извлечь текст из файла")
    findings, total = await check_text(text, lexicon)
    return _to_response(findings, total, text)
