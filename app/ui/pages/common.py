"""Общие элементы страниц со справочными и операционными таблицами."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QMessageBox, QDialog, QFormLayout, QLineEdit,
    QDoubleSpinBox, QSpinBox, QComboBox, QDateEdit, QDialogButtonBox,
)
from sqlalchemy import select


@dataclass
class FieldSpec:
    """Описание поля простой формы добавления записи."""
    name: str
    label: str
    kind: str = "text"
    required: bool = False
    default: Any = ""


class RecordDialog(QDialog):
    """Универсальный диалог добавления записи в таблицу."""

    def __init__(self, title: str, fields: list[FieldSpec], parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(390)
        self._widgets: dict[str, QWidget] = {}
        layout = QVBoxLayout(self)
        form = QFormLayout()
        for spec in fields:
            if spec.kind == "number":
                widget = QDoubleSpinBox()
                widget.setRange(0, 1_000_000_000)
                widget.setDecimals(2)
                widget.setValue(float(spec.default or 0))
            elif spec.kind == "integer":
                widget = QSpinBox()
                widget.setRange(0, 2_000_000_000)
                widget.setValue(int(spec.default or 0))
            elif spec.kind == "date":
                widget = QDateEdit()
                widget.setCalendarPopup(True)
                widget.setDisplayFormat("dd.MM.yyyy")
                widget.setDate(date.today())
            elif spec.kind == "status":
                widget = QComboBox()
                widget.addItems(spec.default if isinstance(spec.default, list) else ["Новый", "В работе", "Завершён"])
            else:
                widget = QLineEdit(str(spec.default or ""))
                if spec.kind == "email":
                    widget.setPlaceholderText("name@example.com")
            widget.setProperty("required", spec.required)
            self._widgets[spec.name] = widget
            form.addRow(spec.label + (" *" if spec.required else ""), widget)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _validate_and_accept(self) -> None:
        for name, widget in self._widgets.items():
            if widget.property("required"):
                is_empty_text = isinstance(widget, QLineEdit) and not widget.text().strip()
                is_empty_number = isinstance(widget, (QDoubleSpinBox, QSpinBox)) and widget.value() <= 0
                if is_empty_text or is_empty_number:
                    QMessageBox.warning(self, "Проверка данных", "Заполните все обязательные поля. Для ID укажите положительное значение.")
                    widget.setFocus()
                    return
        self.accept()

    def values(self) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for name, widget in self._widgets.items():
            if isinstance(widget, QLineEdit):
                result[name] = widget.text().strip()
            elif isinstance(widget, (QDoubleSpinBox, QSpinBox)):
                value = widget.value()
                if name.endswith("_id") and value <= 0:
                    value = None
                result[name] = value
            elif isinstance(widget, QComboBox):
                result[name] = widget.currentText()
            elif isinstance(widget, QDateEdit):
                result[name] = widget.date().toPython()
        return result


class TablePage(QWidget):
    """Базовая страница, выводящая записи выбранной ORM-модели."""

    page_title = "Данные"
    model = None
    columns: list[tuple[str, str]] = []
    fields: list[FieldSpec] = []

    def __init__(self, session_factory, user, parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        self.user = user
        self.role_name = user.role.name if getattr(user, "role", None) else ""
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        heading = QLabel(self.page_title)
        heading.setObjectName("pageHeading")
        root.addWidget(heading)
        toolbar = QHBoxLayout()
        self.add_button = QPushButton("Добавить")
        self.delete_button = QPushButton("Удалить выбранную")
        self.refresh_button = QPushButton("Обновить")
        self.add_button.clicked.connect(self.add_record)
        self.delete_button.clicked.connect(self.delete_record)
        self.refresh_button.clicked.connect(self.refresh)
        can_edit = self.role_name in {"Администратор", "Маркетолог"}
        self.add_button.setEnabled(can_edit and bool(self.fields))
        self.delete_button.setEnabled(self.role_name == "Администратор" or (can_edit and self.page_title in {"Клиенты", "Кампании", "Лиды", "Продажи"}))
        toolbar.addWidget(self.add_button)
        toolbar.addWidget(self.delete_button)
        toolbar.addStretch(1)
        toolbar.addWidget(self.refresh_button)
        root.addLayout(toolbar)
        self.table = QTableWidget(0, len(self.columns))
        self.table.setHorizontalHeaderLabels([label for label, _ in self.columns])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.table, 1)
        self.note = QLabel("Данные отображаются из PostgreSQL. Для добавления записи используйте кнопку «Добавить».")
        self.note.setObjectName("mutedNote")
        root.addWidget(self.note)

    def _format_value(self, obj, attribute: str) -> str:
        value = getattr(obj, attribute, "")
        if value is None:
            return "—"
        if isinstance(value, Decimal):
            return f"{value:,.2f}"
        if isinstance(value, (date,)):
            return value.strftime("%d.%m.%Y")
        if hasattr(value, "strftime"):
            return value.strftime("%d.%m.%Y %H:%M")
        if isinstance(value, bool):
            return "Да" if value else "Нет"
        return str(value)

    def refresh(self) -> None:
        if self.model is None:
            return
        try:
            with self.session_factory() as session:
                records = session.scalars(select(self.model).order_by(self.model.id.desc())).all()
                self.table.setRowCount(len(records))
                for row_index, record in enumerate(records):
                    for column_index, (_, attr) in enumerate(self.columns):
                        text = self._format_value(record, attr)
                        item = QTableWidgetItem(text)
                        item.setData(Qt.ItemDataRole.UserRole, record.id)
                        self.table.setItem(row_index, column_index, item)
                self.table.resizeColumnsToContents()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Ошибка чтения", f"Не удалось получить данные.\n{exc}")

    def add_record(self) -> None:
        if not self.fields:
            return
        dialog = RecordDialog(f"Добавление: {self.page_title.lower()}", self.fields, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            with self.session_factory() as session:
                record = self.model(**dialog.values())
                session.add(record)
                session.commit()
            self.refresh()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Ошибка сохранения", f"Не удалось сохранить запись.\n{exc}")

    def delete_record(self) -> None:
        selected = self.table.selectionModel().selectedRows()
        if not selected:
            QMessageBox.information(self, "Удаление", "Сначала выберите запись в таблице.")
            return
        if QMessageBox.question(self, "Подтверждение", "Удалить выбранную запись?") != QMessageBox.StandardButton.Yes:
            return
        row = selected[0].row()
        record_id = None
        for col in range(self.table.columnCount()):
            item = self.table.item(row, col)
            if item is not None:
                record_id = item.data(Qt.ItemDataRole.UserRole)
                if record_id is not None:
                    break
        if record_id is None:
            return
        try:
            with self.session_factory() as session:
                record = session.get(self.model, record_id)
                if record is not None:
                    session.delete(record)
                    session.commit()
            self.refresh()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Ошибка удаления", f"Не удалось удалить запись. Возможно, она связана с другими данными.\n{exc}")
