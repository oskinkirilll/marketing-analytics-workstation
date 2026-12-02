"""Настройка SQLAlchemy и управление сессиями PostgreSQL."""
from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.db.base import Base


engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    future=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session():
    """Создаёт новую сессию базы данных.

    Сессию следует использовать через контекстный менеджер:
        with get_session() as session:
            ...
    """
    return SessionLocal()


def init_database() -> None:
    """Создаёт таблицы приложения, если они ещё не существуют."""
    # Импорт нужен для регистрации всех моделей в метаданных SQLAlchemy.
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
