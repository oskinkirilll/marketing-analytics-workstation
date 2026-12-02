"""ORM-модели предметной области аналитического модуля маркетолога.

Модели описывают пользователей, клиентов, кампании, показатели рекламы,
обращения, продажи, сегменты аудитории и служебные записи приложения.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Role(Base):
    """Роль определяет набор разрешений пользователя."""

    __tablename__ = "roles"
    __table_args__ = (
        UniqueConstraint("name", name="uq_roles_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="", server_default="")

    users: Mapped[list["User"]] = relationship(back_populates="role")


class User(Base):
    """Учётная запись сотрудника, работающего с приложением."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("username", name="uq_users_username"),
        Index("ix_users_role_id", "role_id"),
        Index("ix_users_is_active", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(60), nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(160), nullable=False, default="", server_default="")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    role: Mapped[Role] = relationship(back_populates="users")
    reports: Mapped[list["MarketingReport"]] = relationship(back_populates="author")
    audit_logs: Mapped[list["AuditLog"]] = relationship(back_populates="user")


class Client(Base):
    """Клиент или организация, с которыми взаимодействует маркетолог."""

    __tablename__ = "clients"
    __table_args__ = (
        Index("ix_clients_name", "name"),
        Index("ix_clients_created_at", "created_at"),
        Index("ix_clients_status", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    company: Mapped[str] = mapped_column(String(160), nullable=False, default="", server_default="")
    email: Mapped[str] = mapped_column(String(160), nullable=False, default="", server_default="")
    phone: Mapped[str] = mapped_column(String(40), nullable=False, default="", server_default="")
    # Текстовое поле сохраняет исходное значение источника при импорте из Excel/CSV.
    source: Mapped[str] = mapped_column(String(80), nullable=False, default="Не указан", server_default="Не указан")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Новый", server_default="Новый")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    leads: Mapped[list["Lead"]] = relationship(back_populates="client")
    sales: Mapped[list["Sale"]] = relationship(back_populates="client")
    interactions: Mapped[list["Interaction"]] = relationship(back_populates="client")
    segment_links: Mapped[list["ClientSegment"]] = relationship(back_populates="client", cascade="all, delete-orphan")


class Product(Base):
    """Товар или услуга, фигурирующие в сделках."""

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_products_price_nonnegative"),
        Index("ix_products_category", "category"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False, default="", server_default="")
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    sale_items: Mapped[list["SaleItem"]] = relationship(back_populates="product")


class Channel(Base):
    """Канал, через который организация продвигает товары и услуги."""

    __tablename__ = "channels"
    __table_args__ = (UniqueConstraint("name", name="uq_channels_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    channel_type: Mapped[str] = mapped_column(String(60), nullable=False, default="Онлайн", server_default="Онлайн")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")

    campaigns: Mapped[list["Campaign"]] = relationship(back_populates="channel")
    interactions: Mapped[list["Interaction"]] = relationship(back_populates="channel")


class Campaign(Base):
    """Рекламная или маркетинговая кампания."""

    __tablename__ = "campaigns"
    __table_args__ = (
        CheckConstraint("budget >= 0", name="ck_campaigns_budget_nonnegative"),
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="ck_campaigns_dates_order",
        ),
        Index("ix_campaigns_channel_id", "channel_id"),
        Index("ix_campaigns_status", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    channel_id: Mapped[int | None] = mapped_column(ForeignKey("channels.id", ondelete="SET NULL"), nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    budget: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Запланирована")

    channel: Mapped[Channel | None] = relationship(back_populates="campaigns")
    metrics: Mapped[list["CampaignMetric"]] = relationship(back_populates="campaign", cascade="all, delete-orphan")
    leads: Mapped[list["Lead"]] = relationship(back_populates="campaign")
    sales: Mapped[list["Sale"]] = relationship(back_populates="campaign")
    interactions: Mapped[list["Interaction"]] = relationship(back_populates="campaign")


class CampaignMetric(Base):
    """Суточные агрегированные показатели конкретной кампании."""

    __tablename__ = "campaign_metrics"
    __table_args__ = (
        UniqueConstraint("campaign_id", "metric_date", name="uq_campaign_metrics_campaign_date"),
        CheckConstraint("impressions >= 0", name="ck_metrics_impressions_nonnegative"),
        CheckConstraint("clicks >= 0", name="ck_metrics_clicks_nonnegative"),
        CheckConstraint("clicks <= impressions", name="ck_metrics_clicks_not_above_impressions"),
        CheckConstraint("conversions >= 0", name="ck_metrics_conversions_nonnegative"),
        CheckConstraint("spend >= 0", name="ck_metrics_spend_nonnegative"),
        CheckConstraint("revenue >= 0", name="ck_metrics_revenue_nonnegative"),
        Index("ix_campaign_metrics_date", "metric_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)
    metric_date: Mapped[date] = mapped_column(Date, nullable=False)
    impressions: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    clicks: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    spend: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0")
    conversions: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    revenue: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0")

    campaign: Mapped[Campaign] = relationship(back_populates="metrics")


class Lead(Base):
    """Обращение потенциального клиента."""

    __tablename__ = "leads"
    __table_args__ = (
        Index("ix_leads_status_created_at", "status", "created_at"),
        Index("ix_leads_campaign_id", "campaign_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int | None] = mapped_column(ForeignKey("clients.id", ondelete="SET NULL"), nullable=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="Новый", server_default="Новый")
    source: Mapped[str] = mapped_column(String(80), nullable=False, default="Не указан", server_default="Не указан")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    client: Mapped[Client | None] = relationship(back_populates="leads")
    campaign: Mapped[Campaign | None] = relationship(back_populates="leads")


class Sale(Base):
    """Продажа или сделка, связанная с клиентом и, при наличии, кампанией."""

    __tablename__ = "sales"
    __table_args__ = (
        CheckConstraint("amount >= 0", name="ck_sales_amount_nonnegative"),
        Index("ix_sales_sale_date", "sale_date"),
        Index("ix_sales_campaign_id", "campaign_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int | None] = mapped_column(ForeignKey("clients.id", ondelete="SET NULL"), nullable=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True)
    sale_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today, server_default=func.current_date())
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default="0")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Оплачена")

    client: Mapped[Client | None] = relationship(back_populates="sales")
    campaign: Mapped[Campaign | None] = relationship(back_populates="sales")
    items: Mapped[list["SaleItem"]] = relationship(back_populates="sale", cascade="all, delete-orphan")


class SaleItem(Base):
    """Строка состава продажи: товар/услуга, количество и цена на момент сделки."""

    __tablename__ = "sale_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_sale_items_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_sale_items_price_nonnegative"),
        Index("ix_sale_items_product_id", "product_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sale_id: Mapped[int] = mapped_column(ForeignKey("sales.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0")

    sale: Mapped[Sale] = relationship(back_populates="items")
    product: Mapped[Product] = relationship(back_populates="sale_items")


class CustomerSegment(Base):
    """Сегмент клиентской аудитории, в том числе рассчитанный моделью ML."""

    __tablename__ = "customer_segments"
    __table_args__ = (UniqueConstraint("name", name="uq_customer_segments_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    client_links: Mapped[list["ClientSegment"]] = relationship(back_populates="segment", cascade="all, delete-orphan")


class ClientSegment(Base):
    """Связь многие-ко-многим между клиентами и сегментами аудитории."""

    __tablename__ = "client_segments"
    __table_args__ = (
        UniqueConstraint("client_id", "segment_id", name="uq_client_segments_pair"),
        Index("ix_client_segments_segment_id", "segment_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    segment_id: Mapped[int] = mapped_column(ForeignKey("customer_segments.id", ondelete="CASCADE"), nullable=False)

    client: Mapped[Client] = relationship(back_populates="segment_links")
    segment: Mapped[CustomerSegment] = relationship(back_populates="client_links")


class Interaction(Base):
    """Контакт с клиентом: звонок, письмо, встреча или другое действие."""

    __tablename__ = "interactions"
    __table_args__ = (
        Index("ix_interactions_client_occurred_at", "client_id", "occurred_at"),
        Index("ix_interactions_campaign_id", "campaign_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    channel_id: Mapped[int | None] = mapped_column(ForeignKey("channels.id", ondelete="SET NULL"), nullable=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True)
    interaction_type: Mapped[str] = mapped_column(String(80), nullable=False, default="Контакт", server_default="Контакт")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    details: Mapped[str] = mapped_column(Text, nullable=False, default="")

    client: Mapped[Client] = relationship(back_populates="interactions")
    channel: Mapped[Channel | None] = relationship(back_populates="interactions")
    campaign: Mapped[Campaign | None] = relationship(back_populates="interactions")


class MarketingReport(Base):
    """Сведения о сформированном отчёте и путь к его файлу."""

    __tablename__ = "marketing_reports"
    __table_args__ = (
        Index("ix_marketing_reports_created_at", "created_at"),
        Index("ix_marketing_reports_created_by", "created_by"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    report_type: Mapped[str] = mapped_column(String(80), nullable=False, default="Общий", server_default="Общий")
    file_path: Mapped[str] = mapped_column(String(500), nullable=False, default="", server_default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    author: Mapped[User | None] = relationship(back_populates="reports")


class AuditLog(Base):
    """Журнал действий пользователей для контроля работы в системе."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_created_at", "created_at"),
        Index("ix_audit_logs_user_id", "user_id"),
        Index("ix_audit_logs_entity", "entity", "entity_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity: Mapped[str] = mapped_column(String(100), nullable=False, default="", server_default="")
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    user: Mapped[User | None] = relationship(back_populates="audit_logs")
