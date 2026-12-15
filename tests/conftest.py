import os

# До импорта app.db при сборе тестов. Не использовать локальную БД из .env.
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
