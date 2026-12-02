"""Первичное заполнение базы ролями и демонстрационными учётными записями."""
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.database import get_session
from app.models import (
    Role, User, Channel, CustomerSegment, Client, Product, Campaign,
    CampaignMetric, Lead, Sale,
)
from app.security import hash_password


DEMO_USERS = [
    ("admin", "Администратор системы", "admin@local", "Admin123!", "Администратор"),
    ("marketer", "Маркетолог", "marketer@local", "Market123!", "Маркетолог"),
    ("analyst", "Аналитик", "analyst@local", "Analyst123!", "Аналитик"),
]


def seed_database() -> None:
    """Создаёт роли и тестовые учётные записи, не перезаписывая существующие."""
    with get_session() as session:
        role_descriptions = {
            "Администратор": "Полный доступ к функциям системы и управлению пользователями.",
            "Маркетолог": "Работа с клиентами, кампаниями, лидами, продажами и отчётами.",
            "Аналитик": "Просмотр данных, аналитики и формирование аналитических отчётов.",
        }
        roles = {}
        for role_name, description in role_descriptions.items():
            role = session.scalar(select(Role).where(Role.name == role_name))
            if role is None:
                role = Role(name=role_name, description=description)
                session.add(role)
                session.flush()
            roles[role_name] = role

        for username, full_name, email, password, role_name in DEMO_USERS:
            user = session.scalar(select(User).where(User.username == username))
            if user is None:
                session.add(
                    User(
                        username=username,
                        full_name=full_name,
                        email=email,
                        password_hash=hash_password(password),
                        role=roles[role_name],
                        is_active=True,
                    )
                )

        if session.scalar(select(Channel).limit(1)) is None:
            session.add_all([
                Channel(name="Контекстная реклама", channel_type="Платная реклама"),
                Channel(name="Социальные сети", channel_type="SMM"),
                Channel(name="Email-рассылка", channel_type="Email"),
                Channel(name="Органический поиск", channel_type="SEO"),
            ])
        if session.scalar(select(CustomerSegment).limit(1)) is None:
            session.add_all([
                CustomerSegment(name="Новые клиенты", description="Клиенты, недавно попавшие в базу."),
                CustomerSegment(name="Постоянные клиенты", description="Клиенты с повторными покупками."),
                CustomerSegment(name="Высокая ценность", description="Клиенты с высоким суммарным чеком."),
            ])

        # Демонстрационные записи создаются один раз и не заменяют пользовательские данные.
        if session.scalar(select(Client).limit(1)) is None:
            session.add_all([
                Client(name="Анна Смирнова", company="ООО Северный проект", email="anna@example.test", phone="+7 900 000-00-01", source="Сайт", status="Постоянный"),
                Client(name="Илья Петров", company="ИП Петров", email="ilya@example.test", phone="+7 900 000-00-02", source="Социальные сети", status="Квалифицирован"),
                Client(name="Мария Волкова", company="ООО Вектор", email="maria@example.test", phone="+7 900 000-00-03", source="Email-рассылка", status="Новый"),
                Client(name="Дмитрий Соколов", company="ООО Маяк", email="dmitry@example.test", phone="+7 900 000-00-04", source="Контекстная реклама", status="Постоянный"),
                Client(name="Елена Орлова", company="ИП Орлова", email="elena@example.test", phone="+7 900 000-00-05", source="Органический поиск", status="Новый"),
            ])
            session.flush()

        if session.scalar(select(Product).limit(1)) is None:
            session.add_all([
                Product(name="Аналитическая консультация", category="Услуги", price=Decimal("12000.00")),
                Product(name="Аудит рекламной кампании", category="Услуги", price=Decimal("18000.00")),
                Product(name="Настройка аналитики", category="Услуги", price=Decimal("9000.00")),
            ])

        if session.scalar(select(Campaign).limit(1)) is None:
            channels = {item.name: item for item in session.scalars(select(Channel)).all()}
            campaign_specs = [
                ("Продвижение в поиске", "Контекстная реклама", Decimal("45000.00")),
                ("Социальные сети — охват", "Социальные сети", Decimal("30000.00")),
                ("Email для действующих клиентов", "Email-рассылка", Decimal("12000.00")),
                ("Органическое продвижение", "Органический поиск", Decimal("22000.00")),
            ]
            campaigns = []
            for name, channel_name, budget in campaign_specs:
                campaign = Campaign(
                    name=name,
                    channel=channels.get(channel_name),
                    start_date=date.today() - timedelta(days=30),
                    end_date=date.today() + timedelta(days=30),
                    budget=budget,
                    status="Активна",
                )
                session.add(campaign)
                campaigns.append(campaign)
            session.flush()
            metric_specs = [
                (12500, 760, Decimal("18500.00"), 64, Decimal("79000.00")),
                (18400, 920, Decimal("14200.00"), 51, Decimal("61500.00")),
                (6200, 540, Decimal("5100.00"), 38, Decimal("42000.00")),
                (9800, 410, Decimal("8700.00"), 27, Decimal("31000.00")),
            ]
            for campaign, values in zip(campaigns, metric_specs):
                impressions, clicks, spend, conversions, revenue = values
                session.add(CampaignMetric(
                    campaign=campaign, metric_date=date.today() - timedelta(days=1),
                    impressions=impressions, clicks=clicks, spend=spend,
                    conversions=conversions, revenue=revenue,
                ))
            clients = session.scalars(select(Client).order_by(Client.id)).all()
            for index, campaign in enumerate(campaigns):
                client = clients[index % len(clients)]
                session.add(Lead(client=client, campaign=campaign, status="В работе", source=campaign.name))
                session.add(Sale(client=client, campaign=campaign, amount=Decimal(str(24000 + index * 6500)), status="Оплачена"))
        session.commit()
