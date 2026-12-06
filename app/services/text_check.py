"""Проверка произвольного текста и файлов."""
import io
import logging
import re

from app.analysis.engine import Finding, analyze_text, tokenize
from app.analysis.lexicon import Lexicon
from app.services import references

logger = logging.getLogger(__name__)


async def check_text(
    text: str, lexicon: Lexicon
) -> tuple[list[Finding], int]:
    """Возвращает (находки, число токенов)."""
    findings = analyze_text(
        text,
        lexicon,
        exceptions=references.get_exceptions(),
        trademarks=references.get_trademarks(),
    )
    return findings, len(tokenize(text))


def extract_text_from_file(content: bytes, filename: str) -> str:
    """TXT / DOCX / PDF -> текст."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "txt":
        return content.decode("utf-8", errors="replace")
    if ext == "docx":
        from docx import Document

        doc = Document(io.BytesIO(content))
        return "\n".join(p.text for p in doc.paragraphs)
    if ext == "pdf":
        from pdfminer.high_level import extract_text

        return extract_text(io.BytesIO(content))
    raise ValueError(f"Неподдерживаемый формат: {ext or filename}")
