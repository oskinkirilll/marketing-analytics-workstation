"""Загрузка настроек приложения и разрешение путей для исходной и EXE-версии."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv


def get_app_root() -> Path:
    """Возвращает каталог проекта или каталог рядом с собранным EXE."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


APP_ROOT = get_app_root()

# В собранной версии .env размещается рядом с MarketingAnalytics.exe.
# При разработке используется .env в корне исходного проекта.
load_dotenv(dotenv_path=APP_ROOT / ".env", override=False)


def resolve_app_path(value: str | Path) -> Path:
    """Преобразует относительный путь в путь относительно каталога приложения."""
    path = Path(value).expanduser()
    return path if path.is_absolute() else (APP_ROOT / path).resolve()


class Settings:
    """Настройки приложения."""

    APP_NAME: str = os.getenv("APP_NAME", "АРМ маркетолога")
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://marketing:marketing@localhost:5433/marketing_db",
    )
    EXPORT_DIR: str = os.getenv("EXPORT_DIR", "exports")

    @property
    def export_path(self) -> Path:
        """Каталог для создаваемых пользователем документов."""
        return resolve_app_path(self.EXPORT_DIR)


settings = Settings()
