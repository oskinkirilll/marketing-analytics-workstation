"""Генерация графической ER-диаграммы (SVG и PNG) при наличии Graphviz."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "diagrams"
OUT.mkdir(parents=True, exist_ok=True)

# Поля указаны в сокращённом виде, чтобы диаграмма оставалась читаемой.
entities = {
    "roles": ["PK id", "UK name", "description"],
    "users": ["PK id", "UK username", "FK role_id", "full_name", "email", "password_hash", "is_active", "created_at"],
    "clients": ["PK id", "name", "company", "email", "phone", "source", "status", "created_at"],
    "products": ["PK id", "name", "category", "price", "is_active"],
    "channels": ["PK id", "UK name", "channel_type", "description"],
    "campaigns": ["PK id", "FK channel_id", "name", "start_date", "end_date", "budget", "status"],
    "campaign_metrics": ["PK id", "FK campaign_id", "metric_date", "impressions", "clicks", "spend", "conversions", "revenue"],
    "leads": ["PK id", "FK client_id", "FK campaign_id", "status", "source", "created_at"],
    "sales": ["PK id", "FK client_id", "FK campaign_id", "sale_date", "amount", "status"],
    "sale_items": ["PK id", "FK sale_id", "FK product_id", "quantity", "unit_price"],
    "customer_segments": ["PK id", "UK name", "description", "created_at"],
    "client_segments": ["PK id", "FK client_id", "FK segment_id", "UK client_id+segment_id"],
    "interactions": ["PK id", "FK client_id", "FK channel_id", "FK campaign_id", "interaction_type", "occurred_at"],
    "marketing_reports": ["PK id", "FK created_by", "title", "report_type", "file_path", "created_at"],
    "audit_logs": ["PK id", "FK user_id", "action", "entity", "entity_id", "created_at"],
}

clusters = {
    "Доступ и аудит": ["roles", "users", "marketing_reports", "audit_logs"],
    "Маркетинговые кампании": ["channels", "campaigns", "campaign_metrics"],
    "Клиенты и сегментация": ["clients", "leads", "interactions", "customer_segments", "client_segments"],
    "Продажи и продукты": ["sales", "sale_items", "products"],
}
relationships = [
    ("roles", "users", "1 : N"),
    ("users", "marketing_reports", "1 : N"),
    ("users", "audit_logs", "1 : N"),
    ("channels", "campaigns", "1 : N"),
    ("campaigns", "campaign_metrics", "1 : N"),
    ("clients", "leads", "1 : N"),
    ("campaigns", "leads", "1 : N"),
    ("clients", "sales", "1 : N"),
    ("campaigns", "sales", "1 : N"),
    ("sales", "sale_items", "1 : N"),
    ("products", "sale_items", "1 : N"),
    ("clients", "client_segments", "1 : N"),
    ("customer_segments", "client_segments", "1 : N"),
    ("clients", "interactions", "1 : N"),
    ("channels", "interactions", "1 : N"),
    ("campaigns", "interactions", "1 : N"),
]

lines = [
    'digraph ER {',
    '  graph [rankdir=LR, splines=polyline, overlap=false, compound=true, nodesep=0.42, ranksep=1.0, bgcolor="white", pad=0.25, fontname="DejaVu Sans", fontsize=18, labelloc="t", label="ER-диаграмма базы данных АРМ маркетолога"];',
    '  node [shape=plain, fontname="DejaVu Sans", fontsize=10];',
    '  edge [color="#526579", fontname="DejaVu Sans", fontsize=9, arrowsize=0.7];',
]
for i, (cluster_name, table_names) in enumerate(clusters.items(), 1):
    lines.append(f'  subgraph cluster_{i} {{')
    lines.append(f'    label="{cluster_name}"; style="rounded,filled"; color="#C8D2DC"; fillcolor="#F6F8FA"; fontname="DejaVu Sans"; fontsize=12;')
    for table in table_names:
        field_rows = "".join(
            f'<TR><TD ALIGN="LEFT" CELLPADDING="4"><FONT POINT-SIZE="9">{field}</FONT></TD></TR>'
            for field in entities[table]
        )
        safe_name = table.upper()
        label = (
            '<<TABLE BORDER="0" CELLBORDER="1" CELLSPACING="0" CELLPADDING="2" COLOR="#9EADBA">'
            f'<TR><TD BGCOLOR="#DCE8F2"><B>{safe_name}</B></TD></TR>{field_rows}</TABLE>>'
        )
        lines.append(f'    "{table}" [label={label}];')
    lines.append('  }')
for source, target, cardinality in relationships:
    lines.append(f'  "{source}" -> "{target}" [label="{cardinality}"];')
lines.append('}')

dot_path = OUT / "er_diagram.dot"
dot_path.write_text("\n".join(lines), encoding="utf-8")
for fmt in ("svg", "png"):
    target = OUT / f"er_diagram.{fmt}"
    subprocess.run(["dot", f"-T{fmt}", str(dot_path), "-o", str(target)], check=True)
    print(f"Создано: {target}")
