"""Точка входа API: python run.py или uvicorn app.main:app"""
import uvicorn

from app.config import settings

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="127.0.0.1", port=settings.port, reload=False)
