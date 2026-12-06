"""Конвертация толковых словарей (двухколоночные PDF) в Markdown + список заголовков.

Запуск: python scripts/convert_tolkovy.py data/dicts/tolkovyj_slovar_chast1_A-N.pdf
Результат: <name>.md (колонки разведены) и <name>.headwords.txt (по слову на строку).
"""
import re
import sys
from pathlib import Path

import pymupdf

# Знаки ударения: U+0301 combining acute + PUA-глифы \uf400-\uf4ff
_STRESS_RE = re.compile(r"[́́\uf400-\uf4ff]")
# Заголовок: КАПС-последовательность (буквы, дефис, пробелы между словами) в начале строки.
# Граница: 2+ пробела, пунктуация, дефис перед строчной буквой (грамматика «-ая»),
# или конец строки. Дефис перед заглавной — часть сложного заголовка.
_CAPS_RE = re.compile(
    r"^([А-ЯЁA-Z][А-ЯЁA-Z\- ]{1,80}?)"
    r"(?=\s{2,}|\s*[,;:.—–()]|\s+-\s*[а-яё]|\s*$|$)"
)


def _is_headword(candidate: str) -> bool:
    c = candidate.strip(" -–—")
    if len(c) < 2:
        return False
    letters = [ch for ch in c if ch.isalpha()]
    return bool(letters) and all(ch.isupper() or ch == "Ё" for ch in letters)


def extract_headword(line: str) -> str | None:
    line = _STRESS_RE.sub("", line).strip()
    m = _CAPS_RE.match(line)
    if not m:
        return None
    cand = re.sub(r"\s+", " ", m.group(1)).strip(" -–—")
    # Отсекаем продолжения определений, начинающиеся с CAPS-аббревиатур-не-заголовков:
    # заголовок не содержит строчных букв, что уже гарантирует regex.
    if not _is_headword(cand):
        return None
    # Убираем порядковые номера значений "2." и сноски
    cand = re.sub(r"\d+$", "", cand).strip()
    return cand or None


def page_columns(page) -> tuple[str, str]:
    """Текст страницы, разведённый на левую и правую колонки."""
    w = page.rect.width
    left_lines: list[tuple[float, str]] = []
    right_lines: list[tuple[float, str]] = []
    for block in page.get_text("dict")["blocks"]:
        if "lines" not in block:
            continue
        col = left_lines if block["bbox"][0] < w * 0.5 else right_lines
        for line in block["lines"]:
            text = "".join(s["text"] for s in line["spans"]).strip()
            if text:
                col.append((line["bbox"][1], text))
    left = "\n".join(t for _, t in sorted(left_lines))
    right = "\n".join(t for _, t in sorted(right_lines))
    return left, right


def convert(pdf_path: Path) -> None:
    doc = pymupdf.open(pdf_path)
    md_path = pdf_path.with_suffix(".md")
    hw_path = pdf_path.with_suffix(".headwords.txt")

    md_parts = [f"# {pdf_path.stem}\n"]
    headwords: list[str] = []
    seen: set[str] = set()

    for i, page in enumerate(doc, 1):
        left, right = page_columns(page)
        md_parts.append(f"\n<!-- стр. {i} -->\n\n{left}\n\n{right}\n")
        for line in (left + "\n" + right).splitlines():
            hw = extract_headword(line)
            if hw:
                key = hw.lower()
                if key not in seen:
                    seen.add(key)
                    headwords.append(hw)
    doc.close()

    md_path.write_text("".join(md_parts), encoding="utf-8")
    hw_path.write_text("\n".join(headwords), encoding="utf-8")
    print(f"{pdf_path.name}: {len(headwords)} заголовков -> {md_path.name}, {hw_path.name}")


def main() -> None:
    for arg in sys.argv[1:]:
        convert(Path(arg))


if __name__ == "__main__":
    main()
