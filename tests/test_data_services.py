"""Автоматизированные проверки импорта, KPI и RFM-сегментации."""
from __future__ import annotations

import tempfile
import unittest
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models import Campaign, CampaignMetric, Channel, Lead
from app.services.data_import import (
    apply_campaign_metrics_preview,
    preview_campaign_metrics,
)
from app.services.kpi import calculate_marketing_kpis
from app.services.analytics import get_campaign_metric_date_bounds, get_campaign_summary
from app.services.segmentation import (
    build_rfm_features,
    fit_kmeans_segmentation,
)


class DataImportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        with self.Session() as session:
            channel = Channel(name="Поиск", channel_type="Реклама")
            session.add(channel)
            session.flush()
            session.add(Campaign(name="Кампания А", channel_id=channel.id, budget=Decimal("10000.00")))
            session.commit()

    def tearDown(self) -> None:
        self.engine.dispose()

    def _csv(self, content: str) -> str:
        temporary = tempfile.NamedTemporaryFile("w", suffix=".csv", encoding="utf-8-sig", newline="", delete=False)
        temporary.write(content)
        temporary.close()
        self.addCleanup(lambda: Path(temporary.name).unlink(missing_ok=True))
        return temporary.name

    def test_preview_parses_russian_headers_and_decimal_comma(self) -> None:
        path = self._csv(
            "Название кампании;Дата;Показы;Клики;Расходы;Конверсии;Выручка\n"
            "Кампания А;25.11.2026;1000;50;1250,50;7;4200,00\n"
        )
        with self.Session() as session:
            preview = preview_campaign_metrics(session, path)
            self.assertEqual(preview.total_rows, 1)
            self.assertEqual(preview.valid_rows, 1)
            self.assertEqual(preview.invalid_rows, 0)
            record = preview.records[0]
            self.assertEqual(record.metric_date, date(2026, 11, 25))
            self.assertEqual(record.spend, Decimal("1250.50"))
            self.assertEqual(record.clicks, 50)

    def test_invalid_clicks_are_rejected(self) -> None:
        path = self._csv(
            "campaign_name;metric_date;impressions;clicks;spend;conversions;revenue\n"
            "Кампания А;2026-11-25;100;101;10;2;20\n"
        )
        with self.Session() as session:
            preview = preview_campaign_metrics(session, path)
            self.assertEqual(preview.valid_rows, 0)
            self.assertEqual(preview.invalid_rows, 1)
            self.assertTrue(any("не может превышать" in issue.message for issue in preview.issues))

    def test_duplicate_rows_inside_file_are_all_rejected(self) -> None:
        path = self._csv(
            "campaign_name;metric_date;impressions;clicks;spend;conversions;revenue\n"
            "Кампания А;2026-11-25;100;10;10;1;30\n"
            "Кампания А;2026-11-25;200;20;20;2;60\n"
        )
        with self.Session() as session:
            preview = preview_campaign_metrics(session, path)
            self.assertEqual(preview.valid_rows, 0)
            self.assertEqual(preview.invalid_rows, 2)

    def test_import_and_skip_existing(self) -> None:
        path = self._csv(
            "campaign_name;metric_date;impressions;clicks;spend;conversions;revenue\n"
            "Кампания А;2026-11-25;100;10;10;1;30\n"
        )
        with self.Session() as session:
            preview = preview_campaign_metrics(session, path)
            result = apply_campaign_metrics_preview(session, preview)
            self.assertEqual(result.inserted, 1)
            self.assertEqual(result.skipped, 0)
            second_preview = preview_campaign_metrics(session, path)
            self.assertEqual(second_preview.rows_matching_existing, 1)
            second_result = apply_campaign_metrics_preview(session, second_preview, duplicate_policy="skip")
            self.assertEqual(second_result.skipped, 1)
            self.assertEqual(session.scalar(select(CampaignMetric.clicks)), 10)

    def test_import_update_existing(self) -> None:
        path = self._csv(
            "campaign_name;metric_date;impressions;clicks;spend;conversions;revenue\n"
            "Кампания А;2026-11-25;100;10;10;1;30\n"
        )
        with self.Session() as session:
            preview = preview_campaign_metrics(session, path)
            apply_campaign_metrics_preview(session, preview)
            replacement_path = self._csv(
                "campaign_name;metric_date;impressions;clicks;spend;conversions;revenue\n"
                "Кампания А;2026-11-25;200;20;25;3;90\n"
            )
            replacement = preview_campaign_metrics(session, replacement_path)
            result = apply_campaign_metrics_preview(session, replacement, duplicate_policy="update")
            self.assertEqual(result.updated, 1)
            self.assertEqual(session.scalar(select(CampaignMetric.clicks)), 20)


class KPITests(unittest.TestCase):
    def test_kpi_values(self) -> None:
        result = calculate_marketing_kpis(
            impressions=1000,
            clicks=100,
            spend=Decimal("500"),
            leads=20,
            conversions=10,
            revenue=Decimal("1500"),
        )
        self.assertAlmostEqual(result.ctr, 10.0)
        self.assertAlmostEqual(result.cpc, 5.0)
        self.assertAlmostEqual(result.cpl, 25.0)
        self.assertAlmostEqual(result.cpa, 50.0)
        self.assertAlmostEqual(result.cr, 10.0)
        self.assertAlmostEqual(result.romi, 200.0)

    def test_zero_denominators_are_undefined(self) -> None:
        result = calculate_marketing_kpis(
            impressions=0, clicks=0, spend=0, leads=0, conversions=0, revenue=0
        )
        self.assertIsNone(result.ctr)
        self.assertIsNone(result.cpc)
        self.assertIsNone(result.cpl)
        self.assertIsNone(result.cpa)
        self.assertIsNone(result.cr)
        self.assertIsNone(result.romi)

    def test_clicks_cannot_exceed_impressions(self) -> None:
        with self.assertRaises(ValueError):
            calculate_marketing_kpis(
                impressions=10, clicks=11, spend=10, leads=1, conversions=1, revenue=20
            )


class AnalyticsFilterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        with self.Session() as session:
            channel = Channel(name="Поиск", channel_type="Реклама")
            session.add(channel)
            session.flush()
            self.campaign = Campaign(name="Кампания А", channel_id=channel.id, budget=Decimal("10000.00"))
            session.add(self.campaign)
            session.flush()
            session.add_all([
                CampaignMetric(
                    campaign_id=self.campaign.id, metric_date=date(2026, 11, 25),
                    impressions=1000, clicks=50, spend=Decimal("100.00"),
                    conversions=5, revenue=Decimal("500.00"),
                ),
                CampaignMetric(
                    campaign_id=self.campaign.id, metric_date=date(2026, 11, 28),
                    impressions=2000, clicks=100, spend=Decimal("300.00"),
                    conversions=10, revenue=Decimal("900.00"),
                ),
                Lead(campaign_id=self.campaign.id, status="Новый", source="Поиск",
                     created_at=datetime(2026, 11, 25, 12, 0, 0)),
                Lead(campaign_id=self.campaign.id, status="Новый", source="Поиск",
                     created_at=datetime(2026, 11, 28, 12, 0, 0)),
            ])
            session.commit()

    def tearDown(self) -> None:
        self.engine.dispose()

    def test_summary_filters_inclusive_date_range_and_leads(self) -> None:
        with self.Session() as session:
            rows = get_campaign_summary(
                session, date_from=date(2026, 11, 25), date_to=date(2026, 11, 25)
            )
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["impressions"], 1000)
            self.assertEqual(rows[0]["clicks"], 50)
            self.assertEqual(rows[0]["leads"], 1)
            self.assertEqual(rows[0]["spend"], 100.0)

    def test_summary_returns_all_dates_and_rejects_reversed_range(self) -> None:
        with self.Session() as session:
            rows = get_campaign_summary(session)
            self.assertEqual(rows[0]["impressions"], 3000)
            self.assertEqual(rows[0]["clicks"], 150)
            self.assertEqual(rows[0]["leads"], 2)
            self.assertEqual(
                get_campaign_metric_date_bounds(session),
                (date(2026, 11, 25), date(2026, 11, 28)),
            )
            with self.assertRaises(ValueError):
                get_campaign_summary(
                    session, date_from=date(2026, 11, 29), date_to=date(2026, 11, 25)
                )

    def test_summary_filters_by_channel(self) -> None:
        with self.Session() as session:
            other_channel = Channel(name="Email", channel_type="Email")
            session.add(other_channel)
            session.flush()
            other_campaign = Campaign(
                name="Кампания Б", channel_id=other_channel.id, budget=Decimal("5000.00")
            )
            session.add(other_campaign)
            session.flush()
            session.add(CampaignMetric(
                campaign_id=other_campaign.id, metric_date=date(2026, 11, 28),
                impressions=500, clicks=25, spend=Decimal("50.00"),
                conversions=2, revenue=Decimal("200.00"),
            ))
            session.commit()
            rows = get_campaign_summary(session, channel_id=other_channel.id)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["campaign_id"], other_campaign.id)
            self.assertEqual(rows[0]["impressions"], 500)


class SegmentationTests(unittest.TestCase):
    def test_rfm_and_kmeans_on_fixed_unit_test_fixture(self) -> None:
        # Фиксированные строки используются только для проверки алгоритма в unit-тесте.
        # Этот набор не применяется для исследовательского обучения моделей и не выдаётся за реальные данные.
        sales = pd.DataFrame([
            {"client_id": 1, "sale_date": date(2026, 11, 28), "amount": 100, "status": "Оплачена"},
            {"client_id": 1, "sale_date": date(2026, 11, 20), "amount": 120, "status": "Оплачена"},
            {"client_id": 2, "sale_date": date(2026, 9, 1), "amount": 50, "status": "Оплачена"},
            {"client_id": 3, "sale_date": date(2026, 11, 26), "amount": 300, "status": "Оплачена"},
            {"client_id": 3, "sale_date": date(2026, 11, 24), "amount": 250, "status": "Оплачена"},
            {"client_id": 3, "sale_date": date(2026, 11, 22), "amount": 275, "status": "Оплачена"},
            {"client_id": 3, "sale_date": date(2026, 11, 20), "amount": 290, "status": "Оплачена"},
            {"client_id": 4, "sale_date": date(2026, 11, 20), "amount": 500, "status": "Оплачена"},
            {"client_id": 4, "sale_date": date(2026, 11, 1), "amount": 450, "status": "Оплачена"},
            {"client_id": 4, "sale_date": date(2026, 10, 1), "amount": 400, "status": "Оплачена"},
        ])
        features = build_rfm_features(sales, reference_date=date(2026, 12, 1))
        self.assertEqual(len(features), 4)
        self.assertTrue(set(["recency_days", "frequency", "monetary"]).issubset(features.columns))
        result = fit_kmeans_segmentation(features, n_clusters=2, random_state=17)
        self.assertEqual(sum(result.cluster_sizes.values()), 4)
        self.assertIsNotNone(result.silhouette)
        self.assertGreaterEqual(result.silhouette, -1.0)
        self.assertLessEqual(result.silhouette, 1.0)

    def test_unpaid_sales_are_excluded(self) -> None:
        sales = pd.DataFrame([
            {"client_id": 1, "sale_date": date(2026, 10, 1), "amount": 100, "status": "Оплачена"},
            {"client_id": 1, "sale_date": date(2026, 10, 2), "amount": 500, "status": "Возврат"},
        ])
        features = build_rfm_features(sales, reference_date=date(2026, 11, 1))
        self.assertEqual(features.loc[0, "frequency"], 1)
        self.assertEqual(features.loc[0, "monetary"], 100.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
