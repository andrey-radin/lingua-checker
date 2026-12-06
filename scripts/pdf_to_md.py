"""Конвертация PDF словарей в Markdown.

Запуск: python scripts/pdf_to_md.py [data/dicts]
Каждый PDF -> одноимённый .md рядом. Текст извлекается постранично
с сохранением порядка; заголовки страниц не добавляются.
"""
import sys
from pathlib import Path

import fitz  # pymupdf


def convert(pdf_path: Path, out_dir: Path) -> Path:
    doc = fitz.open(pdf_path)
    out_path = out_dir / (pdf_path.stem + ".md")
    parts = [
        f"# {pdf_path.stem}\n",
        f"> Источник: {pdf_path.name} · {doc.page_count} стр.\n",
    ]
    for i, page in enumerate(doc, 1):
        text = page.get_text("text", sort=True)
        if text.strip():
            parts.append(f"\n<!-- стр. {i} -->\n\n{text.strip()}\n")
    doc.close()
    out_path.write_text("".join(parts), encoding="utf-8")
    return out_path


def main() -> None:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/dicts")
    pdfs = sorted(src.glob("*.pdf"))
    if not pdfs:
        print("PDF не найдены в", src)
        return
    for pdf in pdfs:
        try:
            out = convert(pdf, src)
            print(f"OK {pdf.name} -> {out.name} ({out.stat().st_size/1e3:.0f} KB)")
        except Exception as e:
            print(f"FAIL {pdf.name}: {e}")


if __name__ == "__main__":
    main()
