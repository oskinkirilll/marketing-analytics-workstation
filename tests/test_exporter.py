"""Интеграционные проверки формирования документов XLSX и DOCX."""
from __future__ import annotations

import tempfile
import unittest
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from docx import Document
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models import Campaign, CampaignMetric, Channel, Client, Lead, Sale
from app.services.exporter import export_docx, export_xlsx


class ExporterTests(unittest.TestCase):
    """Проверяет реальное создание и чтение Excel- и Word-файлов."""

    def setUp(self) -> None:
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.addCleanup(self.engine.dispose)

        with self.Session() as session:
            channel = Channel(name="Email", channel_type="Email")
            client = Client(
                name="Тестовый клиент",
                company="ООО Тест",
                email="test@example.test",
                phone="+7 900 000-00-00",
                source="Email",
                status="Новый",
            )
            campaign = Campaign(
                name="Тестовая кампания",
                channel=channel,
                start_date=date(2026, 11, 1),
                end_date=date(2026, 11, 30),
                budget=Decimal("10000.00"),
                status="Завершена",
            )
            session.add_all([channel, client, campaign])
            session.flush()
            session.add_all([
                CampaignMetric(
                    campaign=campaign,
                    metric_date=date(2026, 11, 25),
                    impressions=1000,
                    clicks=80,
                    spend=Decimal("500.00"),
                    conversions=5,
                    revenue=Decimal("1500.00"),
                ),
                Lead(
                    client=client,
                    campaign=campaign,
                    status="Квалифицирован",
                    source="Email",
                    created_at=datetime(2026, 11, 25, 12, 0),
                ),
                Sale(
                    client=client,
                    campaign=campaign,
                    sale_date=date(2026, 11, 25),
                    amount=Decimal("1200.00"),
                    status="Оплачена",
                ),
                Sale(
                    client=client,
                    campaign=campaign,
                    sale_date=date(2026, 11, 25),
                    amount=Decimal("300.00"),
                    status="Отменена",
                ),
            ])
            session.commit()

    def test_xlsx_export_contains_summary_and_campaign_sheets(self) -> None:
        output = Path(self.temp_dir.name) / "nested" / "marketing_report.xlsx"
        with self.Session() as session:
            saved_path = export_xlsx(session, str(output))

        self.assertTrue(output.exists())
        self.assertEqual(Path(saved_path), output.resolve())
        workbook = load_workbook(output, data_only=True)
        self.addCleanup(workbook.close)
        self.assertEqual(workbook.sheetnames, ["Сводка", "Кампании"])

        summary = workbook["Сводка"]
        summary_values = {summary.cell(row, 1).value: summary.cell(row, 2).value for row in range(2, summary.max_row + 1)}
        self.assertEqual(summary_values["Клиенты"], 1)
        self.assertEqual(summary_values["Лиды"], 1)
        self.assertEqual(summary_values["Продажи"], 1)
        self.assertAlmostEqual(summary_values["Выручка"], 1200.0, places=2)
        self.assertAlmostEqual(summary_values["Расходы на рекламу"], 500.0, places=2)

        campaigns = workbook["Кампании"]
        self.assertEqual(campaigns.max_row, 2)
        self.assertEqual(campaigns.cell(2, 1).value, "Тестовая кампания")
        self.assertEqual(campaigns.cell(2, 2).value, 1000)
        self.assertEqual(campaigns.cell(2, 3).value, 80)
        self.assertAlmostEqual(campaigns.cell(2, 5).value, 500.0, places=2)
        self.assertAlmostEqual(campaigns.cell(2, 7).value, 1500.0, places=2)
        self.assertTrue(campaigns.auto_filter.ref)

    def test_docx_export_contains_summary_and_campaign_details(self) -> None:
        output = Path(self.temp_dir.name) / "nested" / "marketing_summary.docx"
        with self.Session() as session:
            saved_path = export_docx(session, str(output))

        self.assertTrue(output.exists())
        self.assertEqual(Path(saved_path), output.resolve())
        document = Document(output)
        paragraph_text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        self.assertIn("Отчёт по маркетинговой деятельности", paragraph_text)
        self.assertIn("Сводные показатели", paragraph_text)
        self.assertIn("Эффективность рекламных кампаний", paragraph_text)
        self.assertGreaterEqual(len(document.tables), 2)

        summary_text = " ".join(cell.text for row in document.tables[0].rows for cell in row.cells)
        campaign_text = " ".join(cell.text for row in document.tables[1].rows for cell in row.cells)
        self.assertIn("Количество клиентов", summary_text)
        self.assertIn("1", summary_text)
        self.assertIn("Тестовая кампания", campaign_text)
        self.assertIn("1000", campaign_text)

    def test_export_adds_extension_when_missing(self) -> None:
        output = Path(self.temp_dir.name) / "without_extension"
        with self.Session() as session:
            xlsx_path = export_xlsx(session, str(output))
            docx_path = export_docx(session, str(output))
        self.assertTrue(Path(xlsx_path).exists())
        self.assertTrue(Path(docx_path).exists())
        self.assertEqual(Path(xlsx_path).suffix, ".xlsx")
        self.assertEqual(Path(docx_path).suffix, ".docx")


if __name__ == "__main__":
    unittest.main()
