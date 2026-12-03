"""Главная страница со сводными показателями маркетинговой деятельности."""
from PySide6.QtWidgets import QWidget, QVBoxLayout, QGridLayout, QLabel, QFrame, QPushButton
from sqlalchemy import select, func

from app.services.analytics import get_dashboard_metrics
from app.models import CampaignMetric


class MetricCard(QFrame):
    """Компактная карточка одного KPI."""

    def __init__(self, title: str, value: str = "—"):
        super().__init__()
        self.setObjectName("metricCard")
        layout = QVBoxLayout(self)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("metricTitle")
        self.value_label = QLabel(value)
        self.value_label.setObjectName("metricValue")
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)


class DashboardPage(QWidget):
    """Сводный экран АРМ маркетолога."""

    def __init__(self, session_factory, user, parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        self.user = user
        root = QVBoxLayout(self)
        title = QLabel("Рабочая панель маркетолога")
        title.setObjectName("pageHeading")
        subtitle = QLabel("Основные показатели и состояние маркетинговой деятельности")
        subtitle.setObjectName("mutedNote")
        root.addWidget(title)
        root.addWidget(subtitle)

        grid = QGridLayout()
        self.cards = {
            "clients": MetricCard("Клиенты"),
            "leads": MetricCard("Лиды"),
            "sales": MetricCard("Продажи"),
            "revenue": MetricCard("Выручка"),
            "spend": MetricCard("Рекламные расходы"),
            "ctr": MetricCard("CTR"),
            "romi": MetricCard("ROMI"),
            "conversions": MetricCard("Конверсии"),
        }
        positions = [(0, 0), (0, 1), (0, 2), (0, 3), (1, 0), (1, 1), (1, 2), (1, 3)]
        for key, (row, col) in zip(self.cards, positions):
            grid.addWidget(self.cards[key], row, col)
        root.addLayout(grid)

        self.hint = QLabel("Показатели рассчитываются автоматически на основании данных, внесённых в систему.")
        self.hint.setObjectName("infoPanel")
        root.addWidget(self.hint)
        refresh = QPushButton("Обновить показатели")
        refresh.clicked.connect(self.refresh)
        root.addWidget(refresh, 0)
        root.addStretch(1)
        self.refresh()

    def refresh(self) -> None:
        with self.session_factory() as session:
            values = get_dashboard_metrics(session)
        self.cards["clients"].set_value(str(values["clients"]))
        self.cards["leads"].set_value(str(values["leads"]))
        self.cards["sales"].set_value(str(values["sales"]))
        self.cards["revenue"].set_value(f"{values['revenue']:,.2f}")
        self.cards["spend"].set_value(f"{values['spend']:,.2f}")
        self.cards["ctr"].set_value(f"{values['ctr']:.2f}%")
        self.cards["romi"].set_value(f"{values['romi']:.2f}%")
        self.cards["conversions"].set_value(str(values["conversions"]))
