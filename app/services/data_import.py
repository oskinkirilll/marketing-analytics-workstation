"""Безопасный предварительный просмотр и импорт статистики кампаний из CSV/XLSX.

Импорт разделён на две операции: preview_campaign_metrics только читает и
проверяет файл, а apply_campaign_metrics_preview записывает подтверждённые
строки. Новые кампании автоматически не создаются.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Literal

import pandas as pd
from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from app.models import Campaign, CampaignMetric

DuplicatePolicy = Literal["skip", "update"]
CENT = Decimal("0.01")

# Допустимые заголовки внешних CSV/XLSX-файлов. Сопоставление не зависит от регистра.
COLUMN_ALIASES: dict[str, set[str]] = {
    "campaign_id": {"campaign_id", "campaign id", "id кампании", "ид кампании", "код кампании"},
    "campaign_name": {"campaign_name", "campaign name", "название кампании", "кампания", "наименование кампании"},
    "metric_date": {"metric_date", "date", "дата", "дата показателей", "дата статистики"},
    "impressions": {"impressions", "показы", "количество показов"},
    "clicks": {"clicks", "клики", "переходы", "количество кликов"},
    "spend": {"spend", "cost", "расходы", "затраты", "расход"},
    "conversions": {"conversions", "конверсии", "конверсия", "количество конверсий"},
    "revenue": {"revenue", "income", "выручка", "доход", "сумма выручки"},
}


@dataclass(frozen=True)
class ImportIssue:
    """Ошибка или предупреждение, привязанное к строке исходного файла."""

    row_number: int
    field: str
    message: str
    raw_value: str = ""


@dataclass(frozen=True)
class ParsedMetric:
    """Проверенная строка статистики, готовая к сохранению."""

    source_row: int
    campaign_id: int
    metric_date: date
    impressions: int
    clicks: int
    spend: Decimal
    conversions: int
    revenue: Decimal
    existing_metric_id: int | None = None


@dataclass
class ImportPreview:
    """Результат предварительной проверки файла без изменения базы данных."""

    source_path: str
    total_rows: int
    records: list[ParsedMetric] = field(default_factory=list)
    issues: list[ImportIssue] = field(default_factory=list)

    @property
    def valid_rows(self) -> int:
        return len(self.records)

    @property
    def invalid_rows(self) -> int:
        return len({issue.row_number for issue in self.issues})

    @property
    def rows_matching_existing(self) -> int:
        return sum(record.existing_metric_id is not None for record in self.records)


@dataclass(frozen=True)
class ImportResult:
    inserted: int
    updated: int
    skipped: int
    invalid: int


def read_campaign_file(path: str | Path, sheet_name: str | int = 0) -> pd.DataFrame:
    """Читает CSV или Excel; кодировка CSV автоматически повторяется с cp1251."""
    file_path = Path(path)
    if not file_path.exists() or not file_path.is_file():
        raise FileNotFoundError(f"Файл не найден: {file_path}")

    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        try:
            return pd.read_csv(file_path, sep=None, engine="python", encoding="utf-8-sig", dtype=object)
        except UnicodeDecodeError:
            return pd.read_csv(file_path, sep=None, engine="python", encoding="cp1251", dtype=object)
    if suffix in {".xlsx", ".xlsm"}:
        return pd.read_excel(file_path, sheet_name=sheet_name, dtype=object)
    raise ValueError("Поддерживаются только файлы CSV, XLSX и XLSM.")


def _normalise_header(value: object) -> str:
    return " ".join(str(value).strip().casefold().replace("ё", "е").split())


def _normalise_columns(frame: pd.DataFrame) -> pd.DataFrame:
    aliases: dict[str, str] = {}
    for canonical, variants in COLUMN_ALIASES.items():
        for variant in variants:
            aliases[_normalise_header(variant)] = canonical

    renamed: dict[object, str] = {}
    for original in frame.columns:
        header = _normalise_header(original)
        renamed[original] = aliases.get(header, header.replace(" ", "_"))

    result = frame.rename(columns=renamed).copy()
    duplicated = result.columns[result.columns.duplicated()].tolist()
    if duplicated:
        raise ValueError("В файле обнаружены повторяющиеся столбцы после сопоставления: " + ", ".join(map(str, duplicated)))

    required = {"metric_date", "impressions", "clicks", "spend", "conversions"}
    missing = sorted(required - set(result.columns))
    if "campaign_id" not in result.columns and "campaign_name" not in result.columns:
        missing.append("campaign_id или campaign_name")
    if missing:
        raise ValueError("В файле отсутствуют обязательные столбцы: " + ", ".join(missing))
    if "revenue" not in result.columns:
        result["revenue"] = Decimal("0.00")
    return result


def _is_empty(value: object) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _parse_decimal(value: object, field_name: str) -> Decimal:
    if _is_empty(value):
        raise ValueError("значение обязательно")
    text = str(value).strip().replace("\u00a0", "").replace(" ", "")
    for symbol in ("₽", "$", "€"):
        text = text.replace(symbol, "")
    # Если встречаются оба разделителя, последний считаем десятичным:
    # поддерживаются записи 1 234,56 и 1,234.56.
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    else:
        text = text.replace(",", ".")
    try:
        number = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("ожидалось числовое значение") from exc
    if not number.is_finite():
        raise ValueError("значение должно быть конечным числом")
    if number < 0:
        raise ValueError("отрицательные значения не допускаются")
    return number.quantize(CENT, rounding=ROUND_HALF_UP) if field_name in {"spend", "revenue"} else number


def _parse_integer(value: object, field_name: str) -> int:
    number = _parse_decimal(value, field_name)
    if number != number.to_integral_value():
        raise ValueError("ожидалось целое число")
    return int(number)


def _parse_date(value: object) -> date:
    if _is_empty(value):
        raise ValueError("дата обязательна")
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    # Сначала проверяем наиболее распространённые строгие форматы, чтобы
    # ISO-даты не интерпретировались неоднозначно как день/месяц.
    for date_format in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y/%m/%d"):
        parsed = pd.to_datetime(text, format=date_format, errors="coerce")
        if not pd.isna(parsed):
            return parsed.date()
    parsed = pd.to_datetime(text, errors="coerce", dayfirst=True)
    if pd.isna(parsed):
        raise ValueError("не удалось распознать дату")
    return parsed.date()


def _parse_campaign_id(value: object) -> int:
    campaign_id = _parse_integer(value, "campaign_id")
    if campaign_id <= 0:
        raise ValueError("ID кампании должен быть положительным целым числом")
    return campaign_id


def preview_campaign_metrics(
    session: Session,
    path: str | Path,
    *,
    sheet_name: str | int = 0,
) -> ImportPreview:
    """Проверяет файл и сопоставляет кампании, не меняя данные в БД."""
    raw = read_campaign_file(path, sheet_name=sheet_name)
    frame = _normalise_columns(raw)
    preview = ImportPreview(source_path=str(Path(path)), total_rows=len(frame))

    campaigns = session.scalars(select(Campaign)).all()
    campaigns_by_id = {campaign.id: campaign for campaign in campaigns}
    campaigns_by_name: dict[str, list[Campaign]] = {}
    for campaign in campaigns:
        campaigns_by_name.setdefault(_normalise_header(campaign.name), []).append(campaign)

    candidates: list[ParsedMetric] = []
    for position, (_, row) in enumerate(frame.iterrows(), start=2):
        row_errors: list[ImportIssue] = []
        campaign_id: int | None = None

        raw_campaign_id = row.get("campaign_id")
        raw_campaign_name = row.get("campaign_name")
        try:
            if not _is_empty(raw_campaign_id):
                campaign_id = _parse_campaign_id(raw_campaign_id)
                if campaign_id not in campaigns_by_id:
                    raise ValueError(f"кампания с ID {campaign_id} не найдена в базе данных")
            elif not _is_empty(raw_campaign_name):
                name_key = _normalise_header(raw_campaign_name)
                matches = campaigns_by_name.get(name_key, [])
                if len(matches) == 1:
                    campaign_id = matches[0].id
                elif not matches:
                    raise ValueError(f"кампания «{str(raw_campaign_name).strip()}» не найдена")
                else:
                    raise ValueError("название кампании неоднозначно; укажите campaign_id")
            else:
                raise ValueError("не указан ID или название кампании")
        except ValueError as exc:
            row_errors.append(ImportIssue(position, "campaign", str(exc), str(raw_campaign_id or raw_campaign_name or "")))

        parsed: dict[str, object] = {}
        parsers = {
            "metric_date": _parse_date,
            "impressions": lambda value: _parse_integer(value, "impressions"),
            "clicks": lambda value: _parse_integer(value, "clicks"),
            "spend": lambda value: _parse_decimal(value, "spend"),
            "conversions": lambda value: _parse_integer(value, "conversions"),
            "revenue": lambda value: Decimal("0.00") if _is_empty(value) else _parse_decimal(value, "revenue"),
        }
        for field_name, parser in parsers.items():
            try:
                parsed[field_name] = parser(row.get(field_name))
            except (ValueError, TypeError, OverflowError) as exc:
                row_errors.append(ImportIssue(position, field_name, str(exc), str(row.get(field_name, ""))))

        if not row_errors and campaign_id is not None:
            impressions = int(parsed["impressions"])
            clicks = int(parsed["clicks"])
            if clicks > impressions:
                row_errors.append(ImportIssue(position, "clicks", "количество кликов не может превышать количество показов", str(clicks)))
            else:
                candidates.append(
                    ParsedMetric(
                        source_row=position,
                        campaign_id=campaign_id,
                        metric_date=parsed["metric_date"],  # type: ignore[arg-type]
                        impressions=impressions,
                        clicks=clicks,
                        spend=parsed["spend"],  # type: ignore[arg-type]
                        conversions=int(parsed["conversions"]),
                        revenue=parsed["revenue"],  # type: ignore[arg-type]
                    )
                )
        preview.issues.extend(row_errors)

    # Все строки с повтором одной пары «кампания — дата» отклоняются, чтобы не суммировать
    # повторные выгрузки автоматически и не выбирать произвольно одну из записей.
    key_to_rows: dict[tuple[int, date], list[ParsedMetric]] = {}
    for record in candidates:
        key_to_rows.setdefault((record.campaign_id, record.metric_date), []).append(record)
    duplicate_source_rows: set[int] = set()
    for key, records in key_to_rows.items():
        if len(records) > 1:
            for record in records:
                duplicate_source_rows.add(record.source_row)
                preview.issues.append(
                    ImportIssue(record.source_row, "campaign_id + metric_date", "в файле повторяется пара «кампания — дата»; все повторные строки исключены", str(key))
                )
    candidates = [record for record in candidates if record.source_row not in duplicate_source_rows]

    existing_keys = [(record.campaign_id, record.metric_date) for record in candidates]
    existing_by_key: dict[tuple[int, date], int] = {}
    if existing_keys:
        existing_rows = session.scalars(
            select(CampaignMetric).where(tuple_(CampaignMetric.campaign_id, CampaignMetric.metric_date).in_(existing_keys))
        ).all()
        existing_by_key = {(item.campaign_id, item.metric_date): item.id for item in existing_rows}

    preview.records = [
        ParsedMetric(
            source_row=record.source_row,
            campaign_id=record.campaign_id,
            metric_date=record.metric_date,
            impressions=record.impressions,
            clicks=record.clicks,
            spend=record.spend,
            conversions=record.conversions,
            revenue=record.revenue,
            existing_metric_id=existing_by_key.get((record.campaign_id, record.metric_date)),
        )
        for record in candidates
    ]
    return preview


def apply_campaign_metrics_preview(
    session: Session,
    preview: ImportPreview,
    *,
    duplicate_policy: DuplicatePolicy = "skip",
) -> ImportResult:
    """Сохраняет проверенные строки одной транзакцией.

    duplicate_policy='skip' оставляет уже существующие значения без изменений;
    duplicate_policy='update' полностью заменяет поля существующей дневной записи.
    """
    if duplicate_policy not in {"skip", "update"}:
        raise ValueError("duplicate_policy должен быть 'skip' или 'update'")

    inserted = updated = skipped = 0
    try:
        for record in preview.records:
            existing = session.scalar(
                select(CampaignMetric).where(
                    CampaignMetric.campaign_id == record.campaign_id,
                    CampaignMetric.metric_date == record.metric_date,
                )
            )
            if existing is not None:
                if duplicate_policy == "skip":
                    skipped += 1
                    continue
                target = existing
                updated += 1
            else:
                target = CampaignMetric(
                    campaign_id=record.campaign_id,
                    metric_date=record.metric_date,
                )
                session.add(target)
                inserted += 1

            target.impressions = record.impressions
            target.clicks = record.clicks
            target.spend = record.spend
            target.conversions = record.conversions
            target.revenue = record.revenue

        session.commit()
    except Exception:
        session.rollback()
        raise

    return ImportResult(
        inserted=inserted,
        updated=updated,
        skipped=skipped,
        invalid=preview.invalid_rows,
    )
