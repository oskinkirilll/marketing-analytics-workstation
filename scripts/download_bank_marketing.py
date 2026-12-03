"""Загрузка официального набора UCI Bank Marketing без генерации данных.

Источник: Moro, Rita, Cortez (2014), UCI Machine Learning Repository, Dataset 222.
Лицензия исходного набора: CC BY 4.0. См. data/external/README.md.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "data" / "external" / "bank-full.csv"
DATASET_URL = "https://archive.ics.uci.edu/static/public/222/bank+marketing.zip"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_dataset(output_path: Path = DEFAULT_OUTPUT) -> Path:
    """Скачивает внешний архив UCI, извлекает исходный bank-full.csv и проверяет его."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        DATASET_URL,
        headers={"User-Agent": "MarketingAnalyticsWorkstation/1.0 (academic project)"},
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            archive_bytes = response.read()
    except Exception as exc:  # noqa: BLE001 - сетевые ошибки выводим пользователю
        raise RuntimeError(
            "Не удалось скачать набор UCI. Проверьте подключение к интернету и повторите запуск. "
            f"Источник: {DATASET_URL}. Причина: {exc}"
        ) from exc

    try:
        outer = zipfile.ZipFile(io.BytesIO(archive_bytes))
        inner_name = next(
            (name for name in outer.namelist() if Path(name).name.lower() == "bank.zip"),
            None,
        )
        if inner_name:
            inner_bytes = outer.read(inner_name)
            inner = zipfile.ZipFile(io.BytesIO(inner_bytes))
            csv_name = next(
                (name for name in inner.namelist() if Path(name).name.lower() == "bank-full.csv"),
                None,
            )
            if not csv_name:
                raise RuntimeError("Внутри bank.zip не найден файл bank-full.csv.")
            payload = inner.read(csv_name)
        else:
            csv_name = next(
                (name for name in outer.namelist() if Path(name).name.lower() == "bank-full.csv"),
                None,
            )
            if not csv_name:
                raise RuntimeError("В архиве UCI не найден файл bank-full.csv.")
            payload = outer.read(csv_name)
    except zipfile.BadZipFile as exc:
        raise RuntimeError("Полученный файл не является корректным ZIP-архивом UCI.") from exc

    output_path.write_bytes(payload)
    try:
        frame = pd.read_csv(output_path, sep=";")
    except Exception as exc:  # noqa: BLE001
        output_path.unlink(missing_ok=True)
        raise RuntimeError("Не удалось прочитать CSV из архива UCI.") from exc

    expected = {"age", "job", "marital", "education", "default", "balance", "housing", "loan",
                "contact", "day", "month", "duration", "campaign", "pdays", "previous", "poutcome", "y"}
    if len(frame) != 45211 or not expected.issubset(frame.columns):
        output_path.unlink(missing_ok=True)
        raise RuntimeError(
            "Полученный файл не соответствует полному набору bank-full.csv: "
            f"строк={len(frame)}, столбцов={len(frame.columns)}."
        )

    metadata = {
        "dataset": "UCI Bank Marketing (bank-full.csv)",
        "uci_dataset_id": 222,
        "source_url": DATASET_URL,
        "license": "CC BY 4.0",
        "rows": int(len(frame)),
        "columns": int(len(frame.columns)),
        "sha256": sha256_file(output_path),
        "downloaded_file": output_path.name,
    }
    metadata_path = output_path.with_name("bank-full.metadata.json")
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Набор данных загружен: {output_path}")
    print(f"Строк: {len(frame)}; столбцов: {len(frame.columns)}")
    print(f"SHA-256: {metadata['sha256']}")
    print(f"Метаданные: {metadata_path}")
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Загрузка набора UCI Bank Marketing")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Путь сохранения bank-full.csv")
    args = parser.parse_args()
    download_dataset(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
