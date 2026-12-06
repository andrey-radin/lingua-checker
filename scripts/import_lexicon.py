"""Импорт нормативных словарей в лексикон.

Официальные словари (9 шт., распоряжения №1102-р, №757-р, №1406-р)
публикуются в электронном виде на ruslang.ru и в Национальном словарном
фонде. Форматы выгрузок уточняются у источника — этот скрипт принимает
самые распространённые: CSV/TSV и JSON.

Использование:
    python scripts/import_lexicon.py data/dicts/foreign_words.csv --dict foreign_words --foreign
    python scripts/import_lexicon.py data/dicts/orthoepic.json --dict orthoepic

Форматы входных файлов:
  CSV/TSV:  word<TAB>normal_form<TAB>pos   (normal_form и pos опциональны)
  JSON:     [{"word": "...", "normal_form": "...", "pos": "NOUN"}, ...]

После импорта перезапустите worker или вызовите POST /api/v1/dictionaries/reload
(для API-процесса) — worker перечитывает лексикон при старте и по таймеру
только справочники, поэтому для словаря нужен рестарт worker.
"""
import argparse
import asyncio
import csv
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import delete, select

from app.db import SessionLocal, init_db
from app.models import DictionaryMeta, LexiconEntry

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("import_lexicon")


async def _dict_id(session, code: str) -> int:
    row = (
        await session.execute(
            select(DictionaryMeta).where(DictionaryMeta.name == code)
        )
    ).scalar_one_or_none()
    if row is None:
        row = DictionaryMeta(name=code, source="import")
        session.add(row)
        await session.flush()
    return row.id


async def import_file(path: Path, dict_name: str, is_foreign: bool) -> int:
    rows: list[tuple[str, str, str]] = []

    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        for item in data:
            if isinstance(item, str):
                rows.append((item, "", "OTHER"))
            else:
                rows.append(
                    (
                        str(item.get("word", "")).strip(),
                        str(item.get("normal_form", "")).strip(),
                        str(item.get("pos", "OTHER")).strip() or "OTHER",
                    )
                )
    else:
        delim = "\t" if path.suffix.lower() in (".tsv", ".tab") else ","
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f, delimiter=delim)
            for parts in reader:
                if not parts or not parts[0].strip():
                    continue
                word = parts[0].strip()
                nf = parts[1].strip() if len(parts) > 1 else ""
                pos = parts[2].strip() if len(parts) > 2 else "OTHER"
                rows.append((word, nf, pos or "OTHER"))

    if not rows:
        logger.warning("no rows in %s", path)
        return 0

    async with SessionLocal() as s:
        did = await _dict_id(s, dict_name)
        # Удаляем старый импорт этого словаря — замена целиком
        await s.execute(
            delete(LexiconEntry).where(LexiconEntry.source_dict == dict_name)
        )
        meta = await s.get(DictionaryMeta, did)
        count = 0
        for word, nf, pos in rows:
            if not word:
                continue
            s.add(
                LexiconEntry(
                    word=word.lower(),
                    normal_form=(nf or word).lower(),
                    pos=pos[:10],
                    source_dict=dict_name,
                    is_foreign=is_foreign,
                    dict_version="",
                )
            )
            count += 1
        if meta:
            meta.word_count = count
        await s.commit()
    logger.info("imported %d entries from %s as %r (foreign=%s)", count, path, dict_name, is_foreign)
    return count


def main() -> None:
    ap = argparse.ArgumentParser(description="Импорт словаря в лексикон")
    ap.add_argument("file", type=Path, help="CSV/TSV/JSON файл словаря")
    ap.add_argument("--dict", required=True, dest="dict_name",
                    help="Имя словаря (source_dict), напр. foreign_words")
    ap.add_argument("--foreign", action="store_true",
                    help="Пометить записи как иностранные слова")
    args = ap.parse_args()

    async def run():
        await init_db()
        await import_file(args.file, args.dict_name, args.foreign)

    asyncio.run(run())


if __name__ == "__main__":
    main()
