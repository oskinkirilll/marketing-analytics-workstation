"""Проверка ORM-схемы на временной SQLite-БД.

Это быстрый smoke-test метаданных и отношений. Он не заменяет интеграционную
проверку PostgreSQL, но позволяет проверить модели без внешнего сервера.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.models import (
    Campaign, CampaignMetric, Channel, Client, Product, Role, Sale, SaleItem, User,
)


def expect_integrity_error(session: Session, record: object, description: str) -> None:
    """Проверяет, что ограничение целостности отклоняет некорректную запись."""
    session.add(record)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        print(f"OK: ограничение сработало — {description}")
    else:
        session.rollback()
        raise AssertionError(f"Ограничение не сработало: {description}")


def main() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    expected = {
        "roles", "users", "clients", "products", "channels", "campaigns",
        "campaign_metrics", "leads", "sales", "sale_items", "customer_segments",
        "client_segments", "interactions", "marketing_reports", "audit_logs",
    }
    assert tables == expected, f"Набор таблиц не совпадает: {sorted(tables ^ expected)}"

    with Session(engine) as session:
        role = Role(name="Маркетолог", description="Тестовая роль")
        channel = Channel(name="Поиск", channel_type="Контекстная реклама")
        client = Client(name="Тестовый клиент")
        product = Product(name="Консультация", price=1000)
        session.add_all([role, channel, client, product])
        session.flush()

        user = User(username="test", full_name="Тестовый пользователь", password_hash="hash", role=role)
        campaign = Campaign(name="Тестовая кампания", channel=channel, budget=5000)
        session.add_all([user, campaign])
        session.flush()

        metric = CampaignMetric(
            campaign=campaign,
            metric_date=date.today(),
            impressions=100,
            clicks=10,
            spend=250,
            conversions=2,
            revenue=1500,
        )
        sale = Sale(client=client, campaign=campaign, amount=1000)
        session.add_all([metric, sale])
        session.flush()
        sale_item = SaleItem(sale=sale, product=product, quantity=1, unit_price=1000)
        session.add(sale_item)
        session.commit()

        assert session.query(CampaignMetric).count() == 1
        assert session.query(SaleItem).count() == 1
        assert session.query(User).one().role.name == "Маркетолог"
        assert session.query(Sale).one().items[0].product.name == "Консультация"

        expect_integrity_error(
            session,
            Campaign(name="Кампания с отрицательным бюджетом", budget=-1),
            "отрицательный рекламный бюджет",
        )
        expect_integrity_error(
            session,
            CampaignMetric(
                campaign=campaign,
                metric_date=date.today(),
                impressions=10,
                clicks=11,
                spend=0,
                conversions=0,
                revenue=0,
            ),
            "число кликов больше числа показов",
        )
        expect_integrity_error(
            session,
            CampaignMetric(
                campaign=campaign,
                metric_date=date.today(),
                impressions=100,
                clicks=10,
                spend=250,
                conversions=2,
                revenue=1500,
            ),
            "дубликат дневной статистики кампании",
        )

    print(f"Успешно: {len(expected)} таблиц; связи и ключевые ограничения проверены.")


if __name__ == "__main__":
    main()
