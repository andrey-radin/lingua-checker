# Contributing в LinguaChecker

Спасибо за интерес! Проект — локальный инструмент, issues и PR приветствуются.

## Окружение

- Python 3.12+, Node.js 20+
- Установка и запуск — см. [README.md](README.md)

## Проверки перед PR

```bash
# Backend
.venv\Scripts\python -m pytest tests -x -q

# Frontend
cd frontend
npm run lint
npm run build
```

## Конвенции

- **Язык**: код и комментарии — английский/русский как в соседних файлах; UI-тексты — только русский.
- **Бэкенд**: FastAPI + SQLAlchemy 2 async + SQLite. Эндпоинты в `app/api/`, бизнес-логика в `app/services/`, правила анализа в `app/analysis/`. Схемы — `app/schemas.py`.
- **Фронтенд**: React + Tailwind v4 + shadcn/ui. Токены в `frontend/src/index.css` (`@theme`), доменные компоненты в `src/components/ui-bits.tsx`, страницы в `src/pages/`.
- **Нарушения**: каждая находка обязана иметь `violation_type`, `confidence`, `norm_ref` (ссылка на норму закона, если применимо).
- **Безопасность**: не коммитить секреты, `.env`, `data/`, `app/static/`. Никаких внешних платных API — проект полностью локальный.

## Лицензия

Код под MIT — публикуя вклад, вы соглашаетесь с условиями [LICENSE](LICENSE).
