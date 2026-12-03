"""Экспериментальная страница RFM-сегментации клиентов."""
from __future__ import annotations

import pandas as pd
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QMessageBox,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from sqlalchemy import select

from app.models import Sale
from app.services.segmentation import (
    build_rfm_features,
    fit_kmeans_segmentation,
)


class SegmentationPage(QWidget):
    def __init__(self, session_factory, user, parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        self.user = user
        self.last_result = None

        root = QVBoxLayout(self)
        heading = QLabel("Сегментация клиентской аудитории")
        heading.setObjectName("pageHeading")
        root.addWidget(heading)
        note = QLabel(
            "Дополнительный аналитический инструмент: формирование RFM-признаков и кластеризация K-means "
            "на основе истории оплаченных продаж из базы данных. Для содержательного результата нужны реальные данные. "
            "Персональные данные клиентов в модель не передаются."
        )
        note.setObjectName("mutedNote")
        note.setWordWrap(True)
        root.addWidget(note)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Количество кластеров:"))
        self.cluster_count = QSpinBox()
        self.cluster_count.setRange(2, 8)
        self.cluster_count.setValue(3)
        controls.addWidget(self.cluster_count)
        self.real_data_button = QPushButton("Обучить на данных БД")
        self.real_data_button.clicked.connect(self.run_real_data)
        controls.addWidget(self.real_data_button)
        controls.addStretch(1)
        root.addLayout(controls)

        self.summary = QLabel("Эксперимент ещё не запускался.")
        self.summary.setObjectName("infoPanel")
        self.summary.setWordWrap(True)
        root.addWidget(self.summary)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["ID клиента", "Recency, дни", "Frequency", "Monetary", "Кластер"])
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.table, 2)

        self.figure = Figure(figsize=(7, 3), tight_layout=True)
        self.canvas = FigureCanvasQTAgg(self.figure)
        root.addWidget(self.canvas, 2)

    def run_real_data(self) -> None:
        try:
            with self.session_factory() as session:
                rows = session.scalars(select(Sale).where(Sale.client_id.is_not(None))).all()
                source = pd.DataFrame([
                    {
                        "client_id": sale.client_id,
                        "sale_date": sale.sale_date,
                        "amount": float(sale.amount),
                        "status": sale.status,
                    }
                    for sale in rows
                ])
            rfm = build_rfm_features(source)
            result = fit_kmeans_segmentation(rfm, n_clusters=self.cluster_count.value())
            self._show_result(result, title="Результат кластеризации по данным БД")
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Недостаточно данных для сегментации",
                f"Не удалось выполнить сегментацию на текущих данных.\n\n{exc}\n\n"
                "Для надёжного эксперимента необходимо достаточное число клиентов с оплаченной историей покупок и различающимися RFM-признаками.",
            )

    def _show_result(self, result, *, title: str) -> None:
        self.last_result = result
        rows = result.labeled_clients
        self.table.setRowCount(len(rows))
        for row_index, row in rows.iterrows():
            values = [
                row["client_id"],
                row["recency_days"],
                row["frequency"],
                f"{row['monetary']:.2f}",
                row["cluster"],
            ]
            for column, value in enumerate(values):
                self.table.setItem(row_index, column, QTableWidgetItem(str(value)))
        self.table.resizeColumnsToContents()

        score = "не рассчитан" if result.silhouette is None else f"{result.silhouette:.3f}"
        self.summary.setText(
            f"{title}. Клиентов: {len(rows)}. Кластеров: {len(result.cluster_sizes)}. "
            f"Silhouette score: {score}. Inertia: {result.inertia:.2f}. "
            f"Размеры кластеров: {result.cluster_sizes}."
        )

        self.figure.clear()
        axis = self.figure.add_subplot(111)
        scatter = axis.scatter(
            rows["recency_days"],
            rows["monetary"],
            c=rows["cluster"],
            cmap="viridis",
            alpha=0.8,
        )
        axis.set_xlabel("Давность последней покупки, дни")
        axis.set_ylabel("Сумма покупок")
        axis.set_title("RFM-сегменты клиентов")
        axis.grid(axis="both", alpha=0.2)
        self.figure.colorbar(scatter, ax=axis, label="Номер кластера")
        self.canvas.draw()
