"""Интерфейс предварительного просмотра и импорта статистики рекламных кампаний."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFileDialog,
    QTableWidget, QTableWidgetItem, QComboBox, QMessageBox, QPlainTextEdit,
)

from app.services.data_import import (
    ImportPreview,
    apply_campaign_metrics_preview,
    preview_campaign_metrics,
)


class ImportPage(QWidget):
    def __init__(self, session_factory, user, parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        self.user = user
        self.preview_result: ImportPreview | None = None
        self.selected_path: str | None = None

        root = QVBoxLayout(self)
        heading = QLabel("Импорт маркетинговых данных")
        heading.setObjectName("pageHeading")
        root.addWidget(heading)

        note = QLabel(
            "Загрузите CSV или XLSX со статистикой кампаний. Система сначала проверит строки "
            "и покажет ошибки; запись в базу выполняется только после отдельного подтверждения."
        )
        note.setObjectName("mutedNote")
        note.setWordWrap(True)
        root.addWidget(note)

        file_row = QHBoxLayout()
        self.path_label = QLabel("Файл не выбран")
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.choose_button = QPushButton("Выбрать файл")
        self.choose_button.clicked.connect(self.choose_file)
        self.preview_button = QPushButton("Проверить файл")
        self.preview_button.clicked.connect(self.create_preview)
        self.preview_button.setEnabled(False)
        file_row.addWidget(self.path_label, 1)
        file_row.addWidget(self.choose_button)
        file_row.addWidget(self.preview_button)
        root.addLayout(file_row)

        policy_row = QHBoxLayout()
        policy_row.addWidget(QLabel("Если запись за эту дату уже существует:"))
        self.policy_combo = QComboBox()
        self.policy_combo.addItem("Пропустить существующую запись", "skip")
        self.policy_combo.addItem("Заменить существующую запись", "update")
        policy_row.addWidget(self.policy_combo)
        policy_row.addStretch(1)
        root.addLayout(policy_row)

        self.summary_label = QLabel("Предварительная проверка ещё не выполнялась.")
        self.summary_label.setObjectName("infoPanel")
        self.summary_label.setWordWrap(True)
        root.addWidget(self.summary_label)

        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels([
            "Строка", "Кампания ID", "Дата", "Показы", "Клики",
            "Расходы", "Конверсии", "Выручка", "В базе",
        ])
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.table, 3)

        root.addWidget(QLabel("Ошибки и замечания"))
        self.issues_text = QPlainTextEdit()
        self.issues_text.setReadOnly(True)
        self.issues_text.setPlaceholderText("Ошибки проверки будут показаны здесь.")
        self.issues_text.setMaximumBlockCount(1000)
        root.addWidget(self.issues_text, 1)

        action_row = QHBoxLayout()
        action_row.addStretch(1)
        self.import_button = QPushButton("Импортировать проверенные строки")
        self.import_button.clicked.connect(self.apply_import)
        self.import_button.setEnabled(False)
        action_row.addWidget(self.import_button)
        root.addLayout(action_row)

        if not self._can_import():
            self.choose_button.setEnabled(False)
            self.preview_button.setEnabled(False)
            self.import_button.setEnabled(False)
            self.summary_label.setText(
                "Текущая роль может просматривать аналитику, но загрузка данных доступна администратору и маркетологу."
            )

    def _can_import(self) -> bool:
        role_name = self.user.role.name if getattr(self.user, "role", None) else ""
        return role_name in {"Администратор", "Маркетолог"}

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите файл статистики",
            "",
            "Файлы данных (*.csv *.xlsx *.xlsm)",
        )
        if path:
            self.selected_path = path
            self.path_label.setText(Path(path).name)
            self.preview_result = None
            self.table.setRowCount(0)
            self.issues_text.clear()
            self.summary_label.setText("Файл выбран. Нажмите «Проверить файл».")
            self.preview_button.setEnabled(True)
            self.import_button.setEnabled(False)

    def create_preview(self) -> None:
        if not self.selected_path:
            return
        try:
            with self.session_factory() as session:
                result = preview_campaign_metrics(session, self.selected_path)
            self.preview_result = result
            self._show_preview(result)
        except Exception as exc:  # Ошибка формата/файла/БД показывается пользователю.
            QMessageBox.critical(self, "Не удалось проверить файл", str(exc))
            self.preview_result = None
            self.import_button.setEnabled(False)

    def _show_preview(self, result: ImportPreview) -> None:
        self.table.setRowCount(len(result.records))
        for row_index, record in enumerate(result.records):
            values = [
                record.source_row,
                record.campaign_id,
                record.metric_date.strftime("%d.%m.%Y"),
                record.impressions,
                record.clicks,
                f"{record.spend:.2f}",
                record.conversions,
                f"{record.revenue:.2f}",
                "Да" if record.existing_metric_id is not None else "Нет",
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row_index, column, item)
        self.table.resizeColumnsToContents()

        self.issues_text.setPlainText(
            "\n".join(
                f"Строка {issue.row_number}, поле {issue.field}: {issue.message}"
                + (f" (значение: {issue.raw_value})" if issue.raw_value else "")
                for issue in result.issues
            ) or "Ошибок не обнаружено."
        )
        self.summary_label.setText(
            f"Всего строк: {result.total_rows}. Готовы к импорту: {result.valid_rows}. "
            f"Строк с ошибками: {result.invalid_rows}. Уже существуют в БД: {result.rows_matching_existing}. "
            "Повторные строки внутри файла исключены."
        )
        self.import_button.setEnabled(self._can_import() and result.valid_rows > 0)

    def apply_import(self) -> None:
        if self.preview_result is None or not self.preview_result.records:
            return
        policy = self.policy_combo.currentData()
        action = "обновить существующие записи" if policy == "update" else "пропустить существующие записи"
        answer = QMessageBox.question(
            self,
            "Подтверждение импорта",
            f"Будут импортированы {self.preview_result.valid_rows} проверенных строк. "
            f"Для уже существующих записей будет выполнено действие: {action}. Продолжить?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            with self.session_factory() as session:
                result = apply_campaign_metrics_preview(session, self.preview_result, duplicate_policy=policy)
            QMessageBox.information(
                self,
                "Импорт завершён",
                f"Добавлено: {result.inserted}\nОбновлено: {result.updated}\n"
                f"Пропущено: {result.skipped}\nСтрок с ошибками: {result.invalid}",
            )
            self.create_preview()
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка сохранения", f"Транзакция отменена.\n\n{exc}")
