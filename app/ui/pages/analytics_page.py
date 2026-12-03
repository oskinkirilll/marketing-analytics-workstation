"""Страница аналитики с фильтрами периода и сравнением кампаний."""
from datetime import date

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QTableWidget, QTableWidgetItem,
    QPushButton, QHBoxLayout, QDateEdit, QComboBox, QMessageBox,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from app.services.analytics import get_campaign_metric_date_bounds, get_campaign_summary
from app.models import Campaign, Channel


def _format_metric(value, suffix: str = "") -> str:
    return "—" if value is None else f"{float(value):,.2f}{suffix}"


def _to_qdate(value: date) -> QDate:
    return QDate(value.year, value.month, value.day)


def _to_date(value: QDate) -> date:
    return date(value.year(), value.month(), value.day())


class AnalyticsPage(QWidget):
    def __init__(self, session_factory, user, parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        self._has_date_bounds = False
        self._last_min_date: date | None = None
        self._last_max_date: date | None = None

        root = QVBoxLayout(self)
        heading = QLabel("Маркетинговая аналитика")
        heading.setObjectName("pageHeading")
        root.addWidget(heading)
        intro = QLabel(
            "Сравнение рекламных кампаний по охвату, затратам, лидам, конверсиям "
            "и возврату маркетинговых инвестиций. Выберите период, канал и кампанию для анализа. "
            "Лиды учитываются по дате создания обращения."
        )
        intro.setObjectName("mutedNote")
        intro.setWordWrap(True)
        root.addWidget(intro)

        filters = QHBoxLayout()
        filters.addWidget(QLabel("С даты:"))
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDisplayFormat("dd.MM.yyyy")
        filters.addWidget(self.date_from)

        filters.addWidget(QLabel("По дату:"))
        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDisplayFormat("dd.MM.yyyy")
        filters.addWidget(self.date_to)

        filters.addWidget(QLabel("Канал:"))
        self.channel_filter = QComboBox()
        self.channel_filter.setMinimumWidth(150)
        filters.addWidget(self.channel_filter)

        filters.addWidget(QLabel("Кампания:"))
        self.campaign_filter = QComboBox()
        self.campaign_filter.setMinimumWidth(190)
        filters.addWidget(self.campaign_filter, 1)

        apply_button = QPushButton("Применить")
        apply_button.clicked.connect(self.refresh)
        filters.addWidget(apply_button)
        reset_button = QPushButton("Весь период")
        reset_button.setObjectName("secondaryButton")
        reset_button.clicked.connect(self.reset_filters)
        filters.addWidget(reset_button)
        root.addLayout(filters)

        self.period_note = QLabel("Период не выбран")
        self.period_note.setObjectName("mutedNote")
        root.addWidget(self.period_note)

        self.table = QTableWidget(0, 12)
        self.table.setHorizontalHeaderLabels([
            "Кампания", "Показы", "Клики", "Лиды", "Расходы", "Конверсии",
            "Выручка", "CTR, %", "CPC", "CPL", "CPA", "ROMI, %",
        ])
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.table, 2)

        self.figure = Figure(figsize=(8, 3), tight_layout=True)
        self.canvas = FigureCanvasQTAgg(self.figure)
        root.addWidget(self.canvas, 1)
        self.refresh()

    def _update_filter_options(self) -> tuple[date | None, date | None]:
        with self.session_factory() as session:
            min_date, max_date = get_campaign_metric_date_bounds(session)
            campaigns = session.query(Campaign).order_by(Campaign.name).all()
            channels = session.query(Channel).order_by(Channel.name).all()
            campaign_options = [(item.id, item.name) for item in campaigns]
            channel_options = [(item.id, item.name) for item in channels]

        selected_campaign_id = self.campaign_filter.currentData() if self.campaign_filter.count() else None
        selected_channel_id = self.channel_filter.currentData() if self.channel_filter.count() else None
        self.channel_filter.blockSignals(True)
        self.channel_filter.clear()
        self.channel_filter.addItem("Все каналы", None)
        for channel_id, channel_name in channel_options:
            self.channel_filter.addItem(channel_name, channel_id)
        if selected_channel_id is not None:
            selected_index = self.channel_filter.findData(selected_channel_id)
            if selected_index >= 0:
                self.channel_filter.setCurrentIndex(selected_index)
        self.channel_filter.blockSignals(False)

        self.campaign_filter.blockSignals(True)
        self.campaign_filter.clear()
        self.campaign_filter.addItem("Все кампании", None)
        for campaign_id, campaign_name in campaign_options:
            self.campaign_filter.addItem(campaign_name, campaign_id)
        if selected_campaign_id is not None:
            selected_index = self.campaign_filter.findData(selected_campaign_id)
            if selected_index >= 0:
                self.campaign_filter.setCurrentIndex(selected_index)
        self.campaign_filter.blockSignals(False)

        if min_date is None or max_date is None:
            today = date.today()
            min_date = max_date = today
        self.date_from.setDateRange(_to_qdate(min_date), _to_qdate(max_date))
        self.date_to.setDateRange(_to_qdate(min_date), _to_qdate(max_date))
        if not self._has_date_bounds:
            self.date_from.setDate(_to_qdate(min_date))
            self.date_to.setDate(_to_qdate(max_date))
            self._has_date_bounds = True
        else:
            # Если пользователь просматривал весь диапазон до его края,
            # автоматически включаем новые даты после импорта.
            if self._last_min_date is not None and self.date_from.date() == _to_qdate(self._last_min_date):
                self.date_from.setDate(_to_qdate(min_date))
            elif self.date_from.date() < _to_qdate(min_date):
                self.date_from.setDate(_to_qdate(min_date))

            if self._last_max_date is not None and self.date_to.date() == _to_qdate(self._last_max_date):
                self.date_to.setDate(_to_qdate(max_date))
            elif self.date_to.date() > _to_qdate(max_date):
                self.date_to.setDate(_to_qdate(max_date))

        self._last_min_date = min_date
        self._last_max_date = max_date
        return min_date, max_date

    def reset_filters(self) -> None:
        self._has_date_bounds = False
        self.channel_filter.setCurrentIndex(0)
        self.campaign_filter.setCurrentIndex(0)
        self.refresh()

    def refresh(self) -> None:
        self._update_filter_options()
        date_from = _to_date(self.date_from.date())
        date_to = _to_date(self.date_to.date())
        campaign_id = self.campaign_filter.currentData()
        channel_id = self.channel_filter.currentData()

        if date_from > date_to:
            QMessageBox.warning(self, "Некорректный период", "Начальная дата не может быть позже конечной.")
            return

        with self.session_factory() as session:
            names = {item.id: item.name for item in session.query(Campaign).all()}
            rows = get_campaign_summary(
                session,
                date_from=date_from,
                date_to=date_to,
                campaign_id=campaign_id,
                channel_id=channel_id,
            )

        campaign_label = self.campaign_filter.currentText()
        channel_label = self.channel_filter.currentText()
        self.period_note.setText(
            f"Период: {date_from:%d.%m.%Y} — {date_to:%d.%m.%Y}  |  "
            f"Канал: {channel_label}  |  Кампания: {campaign_label}  |  "
            f"Найдено кампаний: {len(rows)}. Лиды учитываются по дате создания обращения."
        )

        self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            values = [
                names.get(row["campaign_id"], f"Кампания #{row['campaign_id']}"),
                row["impressions"], row["clicks"], row["leads"],
                f"{row['spend']:,.2f}", row["conversions"], f"{row['revenue']:,.2f}",
                _format_metric(row["ctr"]), _format_metric(row["cpc"]),
                _format_metric(row["cpl"]), _format_metric(row["cpa"]),
                _format_metric(row["romi"]),
            ]
            for col, value in enumerate(values):
                self.table.setItem(row_index, col, QTableWidgetItem(str(value)))
        self.table.resizeColumnsToContents()

        self.figure.clear()
        axis = self.figure.add_subplot(111)
        if rows:
            labels = [names.get(row["campaign_id"], str(row["campaign_id"])) for row in rows]
            romi_values = [0.0 if row["romi"] is None else row["romi"] for row in rows]
            axis.bar(labels, romi_values)
            axis.set_ylabel("ROMI, %")
            axis.set_title(f"Сравнение ROMI за {date_from:%d.%m.%Y} — {date_to:%d.%m.%Y}")
            axis.tick_params(axis="x", rotation=20, labelsize=8)
            axis.grid(axis="y", alpha=0.25)
        else:
            axis.text(0.5, 0.5, "За выбранный период данных нет", ha="center", va="center")
            axis.set_axis_off()
        self.canvas.draw()
