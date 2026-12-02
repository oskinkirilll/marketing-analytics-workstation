"""Агрегирование маркетинговых данных и расчёт показателей для экранов приложения."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Campaign, CampaignMetric, Client, Lead, Sale
from app.services.kpi import calculate_marketing_kpis


def _decimal(value) -> Decimal:
    return Decimal(str(value or 0))


def _display_value(value: float | None) -> float:
    """Для старых карточек интерфейса неопределённые значения отображаем как 0.

    В расчётном сервисе KPI такие случаи остаются None; это преобразование
    применяется только на уровне агрегированных показателей для UI.
    """
    return 0.0 if value is None else float(value)


def get_campaign_metric_date_bounds(session: Session) -> tuple[date | None, date | None]:
    """Возвращает минимальную и максимальную даты загруженной статистики."""
    minimum, maximum = session.execute(
        select(func.min(CampaignMetric.metric_date), func.max(CampaignMetric.metric_date))
    ).one()
    return minimum, maximum


def get_dashboard_metrics(session: Session) -> dict[str, float | int]:
    """Возвращает сводные показатели.

    Выручка карточки — сумма оплаченных продаж. ROMI рассчитывается отдельно
    на атрибутированной выручке из статистики рекламных кампаний.
    """
    clients_count = session.scalar(select(func.count(Client.id))) or 0
    leads_count = session.scalar(select(func.count(Lead.id))) or 0
    sales_count = session.scalar(select(func.count(Sale.id)).where(Sale.status == "Оплачена")) or 0
    sales_revenue = _decimal(
        session.scalar(select(func.sum(Sale.amount)).where(Sale.status == "Оплачена"))
    )
    attributed_revenue = _decimal(session.scalar(select(func.sum(CampaignMetric.revenue))))
    spend = _decimal(session.scalar(select(func.sum(CampaignMetric.spend))))
    impressions = session.scalar(select(func.sum(CampaignMetric.impressions))) or 0
    clicks = session.scalar(select(func.sum(CampaignMetric.clicks))) or 0
    conversions = session.scalar(select(func.sum(CampaignMetric.conversions))) or 0
    kpis = calculate_marketing_kpis(
        impressions=impressions,
        clicks=clicks,
        spend=spend,
        leads=leads_count,
        conversions=conversions,
        revenue=attributed_revenue,
    )
    return {
        "clients": int(clients_count),
        "leads": int(leads_count),
        "sales": int(sales_count),
        "revenue": float(sales_revenue),
        "attributed_revenue": float(attributed_revenue),
        "spend": float(spend),
        "impressions": int(impressions),
        "clicks": int(clicks),
        "conversions": int(conversions),
        "ctr": _display_value(kpis.ctr),
        "cpc": _display_value(kpis.cpc),
        "cpl": _display_value(kpis.cpl),
        "cpa": _display_value(kpis.cpa),
        "cr": _display_value(kpis.cr),
        "romi": _display_value(kpis.romi),
    }


def get_campaign_summary(
    session: Session,
    date_from: date | None = None,
    date_to: date | None = None,
    campaign_id: int | None = None,
    channel_id: int | None = None,
) -> list[dict[str, object]]:
    """Собирает показатели по кампаниям с фильтрацией по датам, кампании и каналу.

    Границы периода включительные. Лиды ограничиваются по created_at тем же
    периодом, чтобы CPL не смешивал данные разных временных интервалов.
    """
    if date_from and date_to and date_from > date_to:
        raise ValueError("Начальная дата периода не может быть позже конечной.")

    metric_conditions = []
    if date_from is not None:
        metric_conditions.append(CampaignMetric.metric_date >= date_from)
    if date_to is not None:
        metric_conditions.append(CampaignMetric.metric_date <= date_to)
    if campaign_id is not None:
        metric_conditions.append(CampaignMetric.campaign_id == campaign_id)
    if channel_id is not None:
        metric_conditions.append(Campaign.channel_id == channel_id)

    metric_statement = select(
        CampaignMetric.campaign_id,
        func.sum(CampaignMetric.impressions),
        func.sum(CampaignMetric.clicks),
        func.sum(CampaignMetric.spend),
        func.sum(CampaignMetric.conversions),
        func.sum(CampaignMetric.revenue),
    ).join(Campaign, Campaign.id == CampaignMetric.campaign_id).where(*metric_conditions).group_by(CampaignMetric.campaign_id)
    rows = session.execute(metric_statement).all()

    lead_conditions = [Lead.campaign_id.is_not(None)]
    if campaign_id is not None:
        lead_conditions.append(Lead.campaign_id == campaign_id)
    if channel_id is not None:
        lead_conditions.append(Campaign.channel_id == channel_id)
    if date_from is not None:
        lead_conditions.append(Lead.created_at >= datetime.combine(date_from, time.min))
    if date_to is not None:
        lead_conditions.append(Lead.created_at < datetime.combine(date_to + timedelta(days=1), time.min))
    leads_by_campaign = dict(
        session.execute(
            select(Lead.campaign_id, func.count(Lead.id))
            .join(Campaign, Campaign.id == Lead.campaign_id)
            .where(*lead_conditions)
            .group_by(Lead.campaign_id)
        ).all()
    )

    result: list[dict[str, object]] = []
    for campaign_id_value, impressions, clicks, spend, conversions, revenue in rows:
        impressions_count = int(impressions or 0)
        clicks_count = int(clicks or 0)
        conversions_count = int(conversions or 0)
        leads_count = int(leads_by_campaign.get(campaign_id_value, 0))
        spend_value = _decimal(spend)
        revenue_value = _decimal(revenue)
        kpis = calculate_marketing_kpis(
            impressions=impressions_count,
            clicks=clicks_count,
            spend=spend_value,
            leads=leads_count,
            conversions=conversions_count,
            revenue=revenue_value,
        )
        result.append({
            "campaign_id": campaign_id_value,
            "impressions": impressions_count,
            "clicks": clicks_count,
            "leads": leads_count,
            "spend": float(spend_value),
            "conversions": conversions_count,
            "revenue": float(revenue_value),
            "ctr": kpis.ctr,
            "cpc": kpis.cpc,
            "cpl": kpis.cpl,
            "cpa": kpis.cpa,
            "cr": kpis.cr,
            "romi": kpis.romi,
        })
    return result
