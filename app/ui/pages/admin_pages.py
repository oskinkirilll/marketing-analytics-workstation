"""Страницы настроек и справки."""
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QFrame
from sqlalchemy import text

from app.config import settings


class SettingsPage(QWidget):
    def __init__(self, session_factory, user, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        title = QLabel("Настройки приложения")
        title.setObjectName("pageHeading")
        root.addWidget(title)
        root.addWidget(QLabel(f"Название приложения: {settings.APP_NAME}"))
        root.addWidget(QLabel(f"Папка экспорта: {settings.export_path}"))
        root.addWidget(QLabel("СУБД: PostgreSQL"))
        root.addWidget(QLabel(f"Текущий пользователь: {user.full_name}"))
        root.addWidget(QLabel(f"Роль: {user.role.name if user.role else 'не определена'}"))
        root.addWidget(QLabel("Строка подключения задаётся в файле .env и не отображается в интерфейсе."))
        root.addStretch(1)


class HelpPage(QWidget):
    def __init__(self, session_factory, user, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        title = QLabel("Справка по системе")
        title.setObjectName("pageHeading")
        root.addWidget(title)
        sections = [
            ("Назначение", "АРМ маркетолога предназначено для ведения клиентской базы, учёта маркетинговых кампаний и анализа их эффективности."),
            ("Работа с данными", "В разделах «Клиенты», «Кампании», «Лиды» и других можно просматривать записи. Пользователи с правами администратора или маркетолога могут добавлять данные."),
            ("Показатели", "CTR = клики / показы × 100%. CPC = расходы / клики. CPA = расходы / конверсии. ROMI = (выручка − расходы) / расходы × 100%."),
            ("Отчёты", "Раздел «Отчёты» позволяет выгружать сводные данные в форматы XLSX и DOCX."),
            ("Автор разработки", "Оськин Кирилл Николаевич. Направление подготовки: 09.03.03 Прикладная информатика."),
        ]
        for heading, body in sections:
            frame = QFrame()
            frame.setObjectName("helpCard")
            box = QVBoxLayout(frame)
            name = QLabel(heading)
            name.setObjectName("helpHeading")
            description = QLabel(body)
            description.setWordWrap(True)
            box.addWidget(name)
            box.addWidget(description)
            root.addWidget(frame)
        root.addStretch(1)
