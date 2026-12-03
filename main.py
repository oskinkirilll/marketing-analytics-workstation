"""Точка входа приложения «АРМ маркетолога»."""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from app.database import init_database
from app.seed import seed_database
from app.ui.login_dialog import LoginDialog
from app.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("АРМ маркетолога")
    app.setOrganizationName("Marketing Analytics Workstation")

    try:
        init_database()
        seed_database()
    except Exception as exc:  # noqa: BLE001 - показываем понятную ошибку подключения
        QMessageBox.critical(
            None,
            "Ошибка подключения к базе данных",
            "Не удалось подключиться к PostgreSQL или подготовить базу данных.\n\n"
            "Проверьте, что контейнер PostgreSQL запущен, а настройки DATABASE_URL "
            "в файле .env указаны верно.\n\n"
            f"Техническая информация: {exc}",
        )
        return 1

    login = LoginDialog()
    if login.exec() != LoginDialog.DialogCode.Accepted or login.current_user is None:
        return 0

    window = MainWindow(login.current_user)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
