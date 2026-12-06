"""Параллельное скачивание файлов по HTTP Range-запросам.

Сервер ruslang.ru throttle'ит ~25 КБ/с на соединение — поэтому файл
режется на куски и качается в 16 потоков.

Запуск: python scripts/pdl.py <url> <dest> [chunks]
"""
import asyncio
import sys
from pathlib import Path

import httpx

CHUNK = 2 * 1024 * 1024  # 2 МБ на кусок
CONCURRENCY = 16
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


async def fetch_range(client, url, start, end, retries=3):
    for attempt in range(retries):
        try:
            r = await client.get(url, headers={**UA, "Range": f"bytes={start}-{end}"})
            if r.status_code in (200, 206) and len(r.content) == end - start + 1:
                return start, r.content
        except Exception:
            pass
        await asyncio.sleep(1 + attempt)
    raise RuntimeError(f"range {start}-{end} failed")


async def download(url: str, dest: Path) -> None:
    async with httpx.AsyncClient(timeout=300, follow_redirects=True) as client:
        head = await client.head(url, headers=UA)
        total = int(head.headers.get("content-length", 0))
        if total <= 0:
            raise RuntimeError("no content-length")
        ranges = [(s, min(s + CHUNK, total) - 1) for s in range(0, total, CHUNK)]
        print(f"{dest.name}: {total/1e6:.1f} MB, {len(ranges)} chunks")

        sem = asyncio.Semaphore(CONCURRENCY)
        results: dict[int, bytes] = {}
        done = 0

        async def worker(rg):
            nonlocal done
            async with sem:
                s, data = await fetch_range(client, url, *rg)
                results[s] = data
                done += 1
                if done % 10 == 0 or done == len(ranges):
                    print(f"  {done}/{len(ranges)} chunks")

        await asyncio.gather(*(worker(rg) for rg in ranges))

        with dest.open("wb") as f:
            for s, _ in ranges:
                f.write(results[s])
        print(f"DONE {dest.name}: {dest.stat().st_size/1e6:.1f} MB")


def main() -> None:
    url, dest = sys.argv[1], Path(sys.argv[2])
    dest.parent.mkdir(parents=True, exist_ok=True)
    asyncio.run(download(url, dest))


if __name__ == "__main__":
    main()
