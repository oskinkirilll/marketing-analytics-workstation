"""Экспорт аналитических данных в XLSX и DOCX."""
from __future__ import annotations

from pathlib import Path
from datetime import datetime

from docx import Document
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from sqlalchemy.orm import Session

from app.config import settings, resolve_app_path
from app.models import Campaign
from app.services.analytics import get_dashboard_metrics, get_campaign_summary


def _export_directory() -> Path:
    """Возвращает доступный каталог экспорта относительно проекта или EXE."""
    path = settings.export_path
    path.mkdir(parents=True, exist_ok=True)
    return path


def _target_path(destination: str | None, default_name: str, suffix: str) -> Path:
    """Нормализует путь экспорта, создаёт родительский каталог и расширение."""
    target = Path(destination).expanduser() if destination else _export_directory() / default_name
    if not target.is_absolute():
        target = resolve_app_path(target)
    if target.suffix.lower() != suffix:
        target = target.with_suffix(suffix)
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def export_xlsx(session: Session, destination: str | None = None) -> str:
    """Формирует Excel-книгу со сводными и покампанийными показателями."""
    target = _target_path(
        destination,
        f"marketing_report_{datetime.now():%Y%m%d_%H%M%S}.xlsx",
        ".xlsx",
    )
    wb = Workbook()
    ws = wb.active
    ws.title = "Сводка"
    metrics = get_dashboard_metrics(session)
    ws.append(["Показатель", "Значение"])
    labels = {
        "clients": "Клиенты", "leads": "Лиды", "sales": "Продажи",
        "revenue": "Выручка", "spend": "Расходы на рекламу",
        "impressions": "Показы", "clicks": "Клики", "conversions": "Конверсии",
        "ctr": "CTR, %", "romi": "ROMI, %",
    }
    for key, label in labels.items():
        ws.append([label, metrics[key]])

    detail = wb.create_sheet("Кампании")
    detail.append(["Кампания", "Показы", "Клики", "Лиды", "Расходы", "Конверсии", "Выручка", "CTR, %", "CPC", "CPL", "CPA", "CR, %", "ROMI, %"])
    campaigns = {item.id: item.name for item in session.query(Campaign).all()}
    for row in get_campaign_summary(session):
        detail.append([
            campaigns.get(row["campaign_id"], f"Кампания #{row['campaign_id']}"),
            row["impressions"], row["clicks"], row["leads"], row["spend"], row["conversions"],
            row["revenue"], row["ctr"], row["cpc"], row["cpl"], row["cpa"], row["cr"], row["romi"],
        ])

    for sheet in (ws, detail):
        sheet.freeze_panes = "A2"
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="234B3A")
            cell.alignment = Alignment(horizontal="center")
        for column_cells in sheet.columns:
            width = min(max(len(str(cell.value or "")) for cell in column_cells) + 3, 32)
            sheet.column_dimensions[column_cells[0].column_letter].width = width
    if detail.max_row > 1:
        detail.auto_filter.ref = detail.dimensions
    for row_index in range(2, detail.max_row + 1):
        for column_index in (5, 7):
            detail.cell(row=row_index, column=column_index).number_format = '#,##0.00'
        for column_index in (8, 12, 13):
            detail.cell(row=row_index, column=column_index).number_format = '0.00'
    for row_index in range(2, ws.max_row + 1):
        if ws.cell(row=row_index, column=1).value in {"Выручка", "Расходы на рекламу"}:
            ws.cell(row=row_index, column=2).number_format = '#,##0.00'
        elif ws.cell(row=row_index, column=1).value in {"CTR, %", "ROMI, %"}:
            ws.cell(row=row_index, column=2).number_format = '0.00'

    wb.properties.title = "Сводный маркетинговый отчёт"
    wb.properties.subject = "Показатели маркетинговых кампаний"
    wb.properties.creator = "АРМ маркетолога"
    wb.save(target)
    return str(target.resolve())


def export_docx(session: Session, destination: str | None = None) -> str:
    """Формирует краткий аналитический отчёт в формате DOCX."""
    target = _target_path(
        destination,
        f"marketing_summary_{datetime.now():%Y%m%d_%H%M%S}.docx",
        ".docx",
    )
    metrics = get_dashboard_metrics(session)
    doc = Document()
    doc.add_heading("Отчёт по маркетинговой деятельности", 0)
    doc.add_paragraph(f"Дата формирования: {datetime.now():%d.%m.%Y %H:%M}")
    doc.add_heading("Сводные показатели", level=1)
    table = doc.add_table(rows=1, cols=2)
    table.style = "Light Shading Accent 1"
    table.rows[0].cells[0].text = "Показатель"
    table.rows[0].cells[1].text = "Значение"
    labels = [
        ("Количество клиентов", metrics["clients"]),
        ("Количество лидов", metrics["leads"]),
        ("Количество продаж", metrics["sales"]),
        ("Выручка", f"{metrics['revenue']:,.2f}"),
        ("Расходы на рекламу", f"{metrics['spend']:,.2f}"),
        ("CTR", f"{metrics['ctr']:.2f}%"),
        ("ROMI", f"{metrics['romi']:.2f}%"),
    ]
    for label, value in labels:
        cells = table.add_row().cells
        cells[0].text = str(label)
        cells[1].text = str(value)
    doc.add_heading("Эффективность рекламных кампаний", level=1)
    campaign_table = doc.add_table(rows=1, cols=6)
    campaign_table.style = "Light Shading Accent 1"
    headers = ["Кампания", "Показы", "Клики", "Расходы", "Выручка", "ROMI, %"]
    for cell, header in zip(campaign_table.rows[0].cells, headers):
        cell.text = header
    campaign_names = {
        item.id: item.name for item in session.query(Campaign).all()
    }
    for row in get_campaign_summary(session):
        cells = campaign_table.add_row().cells
        values = [
            campaign_names.get(row["campaign_id"], f"Кампания #{row['campaign_id']}"),
            str(row["impressions"]),
            str(row["clicks"]),
            f"{row['spend']:,.2f}",
            f"{row['revenue']:,.2f}",
            "—" if row["romi"] is None else f"{row['romi']:.2f}",
        ]
        for cell, value in zip(cells, values):
            cell.text = value

    doc.add_paragraph("Примечание: показатели рассчитываются на основании данных, внесённых в систему.")
    doc.save(target)
    return str(target.resolve())
