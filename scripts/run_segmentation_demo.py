"""Демонстрационный запуск RFM + K-means на синтетических транзакциях."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Добавляем корень проекта, чтобы скрипт запускался из корневой папки Windows.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.segmentation import (
    build_rfm_features,
    fit_kmeans_segmentation,
    generate_synthetic_sales,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Демонстрация сегментации клиентов RFM + K-means")
    parser.add_argument("--clusters", type=int, default=3, help="Количество кластеров (по умолчанию: 3)")
    parser.add_argument("--output", default="exports/rfm_segmentation_demo.csv", help="Путь к CSV с результатами")
    args = parser.parse_args()

    sales = generate_synthetic_sales()
    rfm = build_rfm_features(sales)
    result = fit_kmeans_segmentation(rfm, n_clusters=args.clusters)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    result.labeled_clients.to_csv(output, index=False, encoding="utf-8-sig")

    print(f"Синтетических транзакций: {len(sales)}")
    print(f"Клиентов после RFM-агрегации: {len(rfm)}")
    print(f"Размеры кластеров: {result.cluster_sizes}")
    print(f"Silhouette score: {result.silhouette:.4f}" if result.silhouette is not None else "Silhouette score: не рассчитан")
    print(f"Inertia: {result.inertia:.4f}")
    print(f"Результат сохранён: {output.resolve()}")
    print("ВНИМАНИЕ: использованы синтетические, а не реальные клиентские данные.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
