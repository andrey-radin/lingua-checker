# LinguaChecker

Локальный инструмент проверки сайтов, текстов и файлов на соответствие
требованиям к государственному языку РФ (ФЗ-168 от 24.06.2025,
ст. 10.1 Закона о защите прав потребителей, ст. 5 ч. 5 ФЗ «О рекламе»,
ФЗ №53-ФЗ).

## Важно: безопасность

Приложение **не имеет аутентификации** — оно биндится на `127.0.0.1` и
предназначено только для локального запуска. Не пробрасывайте порт наружу
и не деплойте как сетевой сервис.

## Конфигурация

Все настройки — через `.env` (см. [.env.example](.env.example)):
`PORT`, `DATABASE_URL`, `MAX_DEPTH_LIMIT`, `MAX_PAGES_LIMIT`,
`MAX_FILE_SIZE_MB`, `FETCH_TIMEOUT_S`, `PAGE_DELAY_S`, `MAX_CONCURRENCY`,
`STEALTH_FALLBACK`. Без `.env` работают значения по умолчанию.

## Запуск

Нужны только Python 3.12+ и Node.js. Docker не требуется.

```bat
:: 1. Зависимости Python (один раз)
python -m venv .venv
.venv\Scripts\pip install -e .

:: 2. Фронтенд (один раз, ~30 сек)
cd frontend && npm install && npm run build && cd ..

:: 3. Запуск: API + worker в двух окнах
start.bat
```

Dev-режим фронтенда: `cd frontend && npm run dev` (Vite на :5173,
проксирует `/api` на :8010).

Открыть http://127.0.0.1:8010

Ручной запуск:

```bat
.venv\Scripts\python run.py          :: API на :8010 (порт в app/config.py)
.venv\Scripts\python -m app.worker   :: воркер сканирований
```

## Что умеет

- **Сканирование сайтов** — BFS-обход через Scrapling (curl_cffi + stealth
  fallback), sitemap-first, лимиты глубины/страниц, пауза/стоп/резюме.
  Прогресс в реальном времени (SSE), состояние в SQLite — переживает рестарт.
- **Проверка текста** — вставка текста или загрузка .txt/.docx/.pdf.
- **Нормативный лексикон** — все словари с ruslang.ru (Распоряжения №1102-р,
  №757-р, №1406-р): орфографический, орфоэпический, иностранных слов,
  толковый (2 части), антонимов, паронимов, синонимов, сокращений,
  топонимов, аббревиатур, омонимов, фразеологический.
- **Отчёты** — экспорт результатов сканирования в XLSX и PDF.
- **Справочники** — товарные знаки и глобальные исключения (слова/бренды,
  которые не считаются нарушениями).
- **Отчёт** — нарушения группируются по нормальной форме с контекстом,
  уверенностью и ссылкой на норму закона.

## Интерфейс

![Дашборд](docs/screenshots/dashboard.png)

*Дашборд: статистика, запуск скана, последние сканирования.*

![Отчёт скана](docs/screenshots/scan-report.png)

*Отчёт сканирования: находки по нормальным формам, правовые основания,
вхождения с контекстом.*

![Проверка текста](docs/screenshots/text-check.png)

*Проверка текста: находки подсвечены в тексте, разбор — в инспекторе.*

![Мобильная версия](docs/screenshots/dashboard-mobile.png)

*Адаптивная вёрстка: навигация в выдвижной панели.*

## Архитектура

```
React SPA (Vite + Tailwind v4 + shadcn/ui) ──► FastAPI (REST + SSE) ──► SQLite (WAL)
                                     ▲                      ▲
                              worker-процесс ── Scrapling ──┘
                              (очередь jobs в той же БД)
```

- `app/analysis/` — токенизатор (pymorphy3), лексикон, движок правил
- `app/scraper/` — краулер на Scrapling
- `app/api/` — REST + SSE + экспорт отчётов
- `app/worker/` — фоновая очередь задач
- `app/services/export.py` — XLSX/PDF отчёты
- `scripts/download_dicts.py` — скачивание PDF словарей с ruslang.ru
- `scripts/pdl.py` — параллельное скачивание (Range-запросы, сервер режет ~25 КБ/с на соединение)
- `scripts/pdf_to_md.py` — PDF → Markdown (одноколоночные)
- `scripts/convert_tolkovy.py` — PDF → Markdown + заголовки (двухколоночные)
- `scripts/build_lexicon.py` — сборка лексикона из .md/.headwords.txt в SQLite
- `scripts/import_lexicon.py` — ручной импорт CSV/TSV/JSON словаря

### Обновление словарей

```bat
.venv\Scripts\python scripts\download_dicts.py   :: PDF с ruslang.ru -> data/dicts/
.venv\Scripts\python scripts\pdl.py <url> <dest>  :: быстрое параллельное скачивание
.venv\Scripts\python scripts\pdf_to_md.py data\dicts
.venv\Scripts\python scripts\convert_tolkovy.py data\dicts\tolkovyj_*.pdf
.venv\Scripts\python scripts\build_lexicon.py data\dicts
:: затем перезапустить worker (лексикон грузится при старте)
:: или нажать «Перезагрузить лексикон» на странице «Словари» для API-процесса
```

## Тесты

```bat
.venv\Scripts\python -m pytest tests -x -q
```

## Юридическая рамка

Движок (`app/analysis/engine.py`) привязывает находки к нормам:
ст. 10.1 ЗоЗПП (информация потребителям на русском, с 01.03.2026),
ст. 5 ч. 5 38-ФЗ (реклама), ФЗ №53-ФЗ. Типы находок: `foreign_word`,
`cyrillic_loanspelling`, `unrecognized_word`, `possible_trademark`.
Инструмент — помощник, а не юридическое заключение.

## Лицензия

[MIT](LICENSE) © Andrey Radin. Вклад — по [CONTRIBUTING.md](CONTRIBUTING.md).
