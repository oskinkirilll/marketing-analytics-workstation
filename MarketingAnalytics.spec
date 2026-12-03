# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: сборка десктопного АРМ маркетолога для Windows."""
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).resolve()

# Собираем данные Qt и Matplotlib, необходимые для графического интерфейса.
datas = [
    (str(ROOT / ".env.example"), "."),
    (str(ROOT / "docker-compose.yml"), "."),
    (str(ROOT / "data" / "sample_campaign_metrics.csv"), "data"),
    (str(ROOT / "models" / "model2.pt"), "models"),
    (str(ROOT / "models" / "preprocessor_model2.joblib"), "models"),
]
binaries = []
hiddenimports = [
    "matplotlib.backends.backend_qtagg",
    "matplotlib.backends.backend_agg",
    "psycopg.pq",
    "psycopg_binary.pq",
    "sqlalchemy.dialects.postgresql.psycopg",
]

for package_name in ("PySide6", "matplotlib", "sklearn", "psycopg", "psycopg_binary", "docx", "openpyxl"):
    package_datas, package_binaries, package_hiddenimports = collect_all(package_name)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hiddenimports

# Диалект PostgreSQL выбирается SQLAlchemy динамически по URL подключения.
hiddenimports += collect_submodules("sqlalchemy.dialects.postgresql")

# Убираем повторяющиеся записи, не меняя порядок сбора.
datas = list(dict.fromkeys(datas))
binaries = list(dict.fromkeys(binaries))
hiddenimports = list(dict.fromkeys(hiddenimports))

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "IPython", "notebook", "jupyterlab", "tensorboard"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MarketingAnalytics",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="MarketingAnalytics",
)
