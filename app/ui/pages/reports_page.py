"""Формирование и сохранение аналитических отчётов."""
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QPushButton, QHBoxLayout, QFileDialog, QMessageBox

from app.database import get_session
from app.config import settings
from app.models import MarketingReport
from app.services.exporter import export_xlsx, export_docx


class ReportsPage(QWidget):
    def __init__(self, session_factory, user, parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        self.user = user
        root = QVBoxLayout(self)
        title = QLabel("Отчёты")
        title.setObjectName("pageHeading")
        root.addWidget(title)
        text = QLabel("Сформируйте сводный отчёт по клиентам, продажам, расходам на рекламу и эффективности кампаний.")
        text.setObjectName("mutedNote")
        root.addWidget(text)

        xlsx_button = QPushButton("Сформировать отчёт Excel (.xlsx)")
        docx_button = QPushButton("Сформировать отчёт Word (.docx)")
        folder_button = QPushButton("Открыть папку с отчётами")
        xlsx_button.clicked.connect(self.create_xlsx)
        docx_button.clicked.connect(self.create_docx)
        folder_button.clicked.connect(self.open_folder)
        root.addWidget(xlsx_button)
        root.addWidget(docx_button)
        root.addWidget(folder_button)
        root.addStretch(1)
        self.status = QLabel("Созданные файлы будут сохраняться в папке exports.")
        self.status.setObjectName("infoPanel")
        root.addWidget(self.status)

    def _save_report_record(self, title: str, report_type: str, path: str) -> None:
        with self.session_factory() as session:
            session.add(MarketingReport(title=title, report_type=report_type, file_path=path, created_by=self.user.id))
            session.commit()

    def create_xlsx(self) -> None:
        default_path = str(settings.export_path / "marketing_report.xlsx")
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить Excel-отчёт", default_path, "Excel (*.xlsx)")
        if not path:
            return
        try:
            with self.session_factory() as session:
                result = export_xlsx(session, path)
            self._save_report_record("Сводный маркетинговый отчёт", "XLSX", result)
            self.status.setText(f"Отчёт сохранён: {result}")
            QMessageBox.information(self, "Готово", f"Excel-отчёт сформирован:\n{result}")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Ошибка экспорта", str(exc))

    def create_docx(self) -> None:
        default_path = str(settings.export_path / "marketing_summary.docx")
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить Word-отчёт", default_path, "Word (*.docx)")
        if not path:
            return
        try:
            with self.session_factory() as session:
                result = export_docx(session, path)
            self._save_report_record("Краткий аналитический отчёт", "DOCX", result)
            self.status.setText(f"Отчёт сохранён: {result}")
            QMessageBox.information(self, "Готово", f"Word-отчёт сформирован:\n{result}")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Ошибка экспорта", str(exc))

    def open_folder(self) -> None:
        folder = settings.export_path
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
