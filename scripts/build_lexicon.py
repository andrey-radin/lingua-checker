"""Построение лексикона из Markdown-версий нормативных словарей.

Вход: data/dicts/*.md (результат scripts/pdf_to_md.py).
Выход: таблица lexicon в SQLite.

Для каждого словаря извлекаются заголовочные слова: текст строки до первой
запятой/скобки, без знаков ударения. Нормальная форма — через pymorphy3.

Запуск: python scripts/build_lexicon.py [data/dicts]
"""
import asyncio
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pymorphy3
from sqlalchemy import delete, select

from app.db import SessionLocal, init_db
from app.models import DictionaryMeta, LexiconEntry

_morph = pymorphy3.MorphAnalyzer()

# файл -> (имя словаря в БД, is_foreign, режим извлечения)
DICT_MAP = {
    "orfograficheskij_slovar": ("Орфографический словарь русского языка", False, "generic"),
    "orfoepicheskij_slovar": ("Орфоэпический словарь русского языка", False, "generic"),
    "slovar_inostr_slov": ("Словарь иностранных слов", True, "caps"),
    "tolkovyj_slovar_chast1_A-N": ("Толковый словарь государственного языка РФ. Часть 1 (А–Н)", False, "headwords"),
    "tolkovyj_slovar_chast2_O-Ja": ("Толковый словарь государственного языка РФ. Часть 2 (О–Я)", False, "headwords"),
    "Slovar_antonimov": ("Словарь антонимов", False, "generic"),
    "Slovar_paronimov": ("Словарь паронимов", False, "generic"),
    "Slovar_sinonimov": ("Словарь синонимов", False, "generic"),
    "Slovar_sokraschenij": ("Словарь сокращений", False, "generic"),
    "Slovar_toponimov": ("Словарь топонимов", False, "generic"),
    "slovar_abbreviatur": ("Словарь аббревиатур", False, "generic"),
    "slovar_omonimov": ("Словарь омонимов", False, "generic"),
    "phraseol_slovar": ("Фразеологический словарь", False, "generic"),
}

_STRESS_RE = re.compile(r"[́́\uf400-\uf4ff]")
_HEADWORD_RE = re.compile(r"^[А-Яа-яЁёA-Za-z][А-Яа-яЁёA-Za-z\- ]*")
# Словарь иностранных слов: заголовки КАПСОМ, формат «СЛОВО, грамматика [этимология]»
_CAPS_HEAD_RE = re.compile(r"^\s*([А-ЯЁ][А-ЯЁA-Z\- ]{1,80}?),")
_SKIP_PREFIXES = ("#", "<!--", ">", "|", "*")


def extract_headwords(md_path: Path, mode: str = "generic") -> list[str]:
    """Заголовочные слова из markdown-версии словаря."""
    words: list[str] = []
    seen: set[str] = set()
    for line in md_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith(_SKIP_PREFIXES):
            continue
        if mode == "caps":
            clean = _STRESS_RE.sub("", line)
            m = _CAPS_HEAD_RE.match(clean)
            if not m:
                continue
            candidate = re.sub(r"\d+$", "", m.group(1)).strip()
            if not candidate:
                continue
        else:
            # Заголовок до первой запятой/скобки/тире-определения
            head = re.split(r"[,;(]|\s[—–-]\s", line, maxsplit=1)[0].strip()
            head = _STRESS_RE.sub("", head)
            if not head or len(head) < 2:
                continue
            m = _HEADWORD_RE.match(head)
            if not m:
                continue
            candidate = m.group(0).strip()
            # Многословные заголовки не нужны: движок матчит по токенам,
            # а предисловия дают мусорные «слова» с пробелами.
            if " " in candidate:
                continue
        key = candidate.lower()
        if key in seen:
            continue
        seen.add(key)
        words.append(candidate)
    return words


def normal_form(word: str) -> str:
    first = word.split()[0].split("-")[0]
    parsed = _morph.parse(first)
    return parsed[0].normal_form if parsed else first.lower()


async def build(src: Path) -> None:
    await init_db()
    total = 0
    async with SessionLocal() as s:
        for stem, (dict_name, is_foreign, mode) in DICT_MAP.items():
            if mode == "headwords":
                src_file = src / f"{stem}.headwords.txt"
                if not src_file.exists():
                    print(f"--- {dict_name}: нет {src_file.name}, пропуск")
                    continue
                words = [
                    ln.strip() for ln in
                    src_file.read_text(encoding="utf-8").splitlines()
                    if ln.strip()
                ]
            else:
                md = src / f"{stem}.md"
                if not md.exists():
                    print(f"--- {dict_name}: нет {md.name}, пропуск")
                    continue
                words = extract_headwords(md, mode)
            # Чистим старый импорт этого словаря
            await s.execute(
                delete(LexiconEntry).where(LexiconEntry.source_dict == dict_name)
            )
            meta = (
                await s.execute(
                    select(DictionaryMeta).where(DictionaryMeta.name == dict_name)
                )
            ).scalar_one_or_none()
            count = 0
            batch = []
            for w in words:
                batch.append(
                    LexiconEntry(
                        word=w.lower()[:500],
                        normal_form=normal_form(w)[:500],
                        pos="OTHER",
                        source_dict=dict_name,
                        is_foreign=is_foreign,
                        dict_version="2025/2026",
                    )
                )
                count += 1
                if len(batch) >= 5000:
                    s.add_all(batch)
                    await s.flush()
                    batch = []
            if batch:
                s.add_all(batch)
            if meta:
                meta.word_count = count
            await s.flush()
            total += count
            print(f"OK {dict_name}: {count} слов (foreign={is_foreign})")
        await s.commit()
    print(f"ИТОГО: {total} записей лексикона")


def main() -> None:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/dicts")
    asyncio.run(build(src))


if __name__ == "__main__":
    main()
