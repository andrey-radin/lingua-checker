"""Скачивание официальных нормативных словарей с ruslang.ru в data/dicts/.

Запуск: python scripts/download_dicts.py
Файлы: PDF (единственный электронный формат на сайте ИРЯ РАН).
"""
import asyncio
import sys
from pathlib import Path

import httpx

BASE = "https://ruslang.ru"
OUT = Path(__file__).resolve().parent.parent / "data" / "dicts"

DICTIONARIES = [
    # (файл, название словаря, распоряжение)
    ("orfograficheskij_slovar.pdf", "Орфографический словарь русского языка", "№1102-р"),
    ("orfoepicheskij_slovar.pdf", "Орфоэпический словарь русского языка", "№1102-р"),
    ("slovar_inostr_slov.pdf", "Словарь иностранных слов", "№1102-р"),
    ("tolkovyj_slovar_chast1_A-N.pdf", "Толковый словарь государственного языка. Часть 1 (А–Н)", "№1102-р"),
    ("tolkovyj_slovar_chast2_O-Ja.pdf", "Толковый словарь государственного языка. Часть 2 (О–Я)", "№1102-р"),
    ("Slovar_antonimov.pdf", "Словарь антонимов", "№757-р"),
    ("Slovar_paronimov.pdf", "Словарь паронимов", "№757-р"),
    ("Slovar_sinonimov.pdf", "Словарь синонимов", "№757-р"),
    ("Slovar_sokraschenij.pdf", "Словарь сокращений", "№757-р"),
    ("Slovar_toponimov.pdf", "Словарь топонимов", "№1406-р"),
    ("slovar_abbreviatur.pdf", "Словарь аббревиатур", "№1406-р"),
    ("slovar_omonimov.pdf", "Словарь омонимов", "№1406-р"),
    ("phraseol_slovar.pdf", "Фразеологический словарь", "№1406-р"),
]


async def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    async with httpx.AsyncClient(
        timeout=120, follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0"},
    ) as client:
        for fname, title, order in DICTIONARIES:
            dest = OUT / fname
            if dest.exists() and dest.stat().st_size > 10_000:
                print(f"skip {fname} (exists)")
                continue
            url = f"{BASE}/sites/default/files/doc/normativnyje_slovari/{fname}"
            try:
                r = await client.get(url)
                if r.status_code != 200:
                    print(f"FAIL {fname}: HTTP {r.status_code}")
                    continue
                dest.write_bytes(r.content)
                print(f"OK {fname}: {len(r.content)/1e6:.1f} MB — {title} ({order})")
            except Exception as e:
                print(f"FAIL {fname}: {e}")


if __name__ == "__main__":
    sys.exit(asyncio.run(main()) or 0)
