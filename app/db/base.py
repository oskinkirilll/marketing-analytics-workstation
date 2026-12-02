"""Базовый класс SQLAlchemy-моделей без создания подключения к СУБД."""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Общий базовый класс ORM-моделей приложения."""
