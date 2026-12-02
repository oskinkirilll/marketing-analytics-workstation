"""Единые формулы ключевых маркетинговых показателей (KPI)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation


def _decimal(value: object, field_name: str) -> Decimal:
    try:
        number = Decimal(str(value if value is not None else 0))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Поле {field_name} должно быть числом.") from exc
    if not number.is_finite() or number < 0:
        raise ValueError(f"Поле {field_name} должно быть конечным неотрицательным числом.")
    return number


def _ratio(numerator: Decimal, denominator: Decimal, multiplier: Decimal = Decimal("1")) -> float | None:
    if denominator == 0:
        return None
    return float(numerator / denominator * multiplier)


@dataclass(frozen=True)
class MarketingKPI:
    """Набор показателей; None означает, что показатель нельзя вычислить."""

    ctr: float | None
    cpc: float | None
    cpl: float | None
    cpa: float | None
    cr: float | None
    romi: float | None

    def as_dict(self) -> dict[str, float | None]:
        return asdict(self)


def calculate_marketing_kpis(
    *,
    impressions: int | float,
    clicks: int | float,
    spend: Decimal | int | float | str,
    leads: int | float,
    conversions: int | float,
    revenue: Decimal | int | float | str,
) -> MarketingKPI:
    """Вычисляет CTR, CPC, CPL, CPA, CR и ROMI.

    Показатели с нулевым знаменателем возвращаются как None, а не как 0:
    это отличает отсутствие возможности расчёта от измеренного нулевого результата.
    """
    numeric_counts: dict[str, Decimal] = {}
    for name, value in {
        "impressions": impressions,
        "clicks": clicks,
        "leads": leads,
        "conversions": conversions,
    }.items():
        numeric_counts[name] = _decimal(value, name)
        if numeric_counts[name] != numeric_counts[name].to_integral_value():
            raise ValueError(f"Поле {name} должно быть целым числом.")

    impressions_d = numeric_counts["impressions"]
    clicks_d = numeric_counts["clicks"]
    leads_d = numeric_counts["leads"]
    conversions_d = numeric_counts["conversions"]
    spend_d = _decimal(spend, "spend")
    revenue_d = _decimal(revenue, "revenue")

    if clicks_d > impressions_d:
        raise ValueError("Количество кликов не может превышать количество показов.")

    return MarketingKPI(
        ctr=_ratio(clicks_d, impressions_d, Decimal("100")),
        cpc=_ratio(spend_d, clicks_d),
        cpl=_ratio(spend_d, leads_d),
        cpa=_ratio(spend_d, conversions_d),
        cr=_ratio(conversions_d, clicks_d, Decimal("100")),
        romi=_ratio(revenue_d - spend_d, spend_d, Decimal("100")),
    )
