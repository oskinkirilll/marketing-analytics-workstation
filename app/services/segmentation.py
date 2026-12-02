"""RFM-подготовка и кластеризация клиентской аудитории методом K-means."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

RFM_COLUMNS = ["recency_days", "frequency", "monetary"]
PAID_STATUSES = {"оплачена", "оплачен", "paid", "completed", "завершена", "завершен"}


@dataclass
class SegmentationResult:
    labeled_clients: pd.DataFrame
    pipeline: Pipeline
    silhouette: float | None
    inertia: float
    cluster_sizes: dict[int, int]
    profiles: pd.DataFrame


def build_rfm_features(
    sales: pd.DataFrame,
    *,
    reference_date: date | None = None,
    paid_statuses: set[str] | None = None,
) -> pd.DataFrame:
    """Строит RFM-таблицу из продаж; персональные данные не используются.

    Ожидаемые столбцы исходного DataFrame: client_id, sale_date, amount, status.
    В расчёт входят только оплаченные продажи. Frequency — количество записей
    о продажах, Monetary — их суммарная стоимость.
    """
    required = {"client_id", "sale_date", "amount", "status"}
    missing = sorted(required - set(sales.columns))
    if missing:
        raise ValueError("Для RFM не хватает столбцов: " + ", ".join(missing))
    if sales.empty:
        raise ValueError("Нельзя построить RFM по пустому набору продаж.")

    data = sales[list(required)].copy()
    data["sale_date"] = pd.to_datetime(data["sale_date"], errors="coerce").dt.date
    data["amount"] = pd.to_numeric(data["amount"], errors="coerce")
    data["status_normalised"] = data["status"].astype(str).str.strip().str.casefold().str.replace("ё", "е")
    statuses = paid_statuses or PAID_STATUSES
    normalised_statuses = {status.casefold().replace("ё", "е") for status in statuses}
    data = data[
        data["client_id"].notna()
        & data["sale_date"].notna()
        & data["amount"].notna()
        & (data["amount"] >= 0)
        & data["status_normalised"].isin(normalised_statuses)
    ].copy()
    if data.empty:
        raise ValueError("Не найдено корректных оплаченных продаж для RFM-анализа.")

    if reference_date is None:
        reference_date = max(data["sale_date"]) + timedelta(days=1)
    elif not isinstance(reference_date, date):
        raise TypeError("reference_date должен иметь тип datetime.date.")

    latest_sales = data.groupby("client_id", as_index=False).agg(
        last_purchase=("sale_date", "max"),
        frequency=("sale_date", "count"),
        monetary=("amount", "sum"),
    )
    latest_sales["recency_days"] = latest_sales["last_purchase"].map(
        lambda last_purchase: (reference_date - last_purchase).days
    )
    if (latest_sales["recency_days"] < 0).any():
        raise ValueError("Дата среза не может быть раньше последней покупки клиента.")

    result = latest_sales[["client_id", *RFM_COLUMNS]].copy()
    result["frequency"] = result["frequency"].astype(int)
    result["monetary"] = result["monetary"].astype(float)
    result["recency_days"] = result["recency_days"].astype(int)
    return result.sort_values("client_id").reset_index(drop=True)


def fit_kmeans_segmentation(
    rfm_features: pd.DataFrame,
    *,
    n_clusters: int = 3,
    random_state: int = 42,
    n_init: int = 10,
) -> SegmentationResult:
    """Обучает StandardScaler + KMeans и возвращает метрики и профили сегментов."""
    missing = sorted(set(RFM_COLUMNS) - set(rfm_features.columns))
    if missing:
        raise ValueError("В таблице RFM отсутствуют признаки: " + ", ".join(missing))
    if len(rfm_features) < 3:
        raise ValueError("Для кластеризации необходимо не менее трёх клиентов.")
    if n_clusters < 2 or n_clusters >= len(rfm_features):
        raise ValueError("Число кластеров должно быть не меньше 2 и меньше числа клиентов.")

    features = rfm_features[RFM_COLUMNS].apply(pd.to_numeric, errors="coerce")
    values = features.to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("RFM-признаки содержат пропуски или бесконечные значения.")
    if np.unique(values, axis=0).shape[0] < n_clusters:
        raise ValueError("Уникальных наборов RFM-признаков меньше, чем задано кластеров.")

    pipeline = Pipeline(
        steps=[
            ("scaler", StandardScaler()),
            ("kmeans", KMeans(n_clusters=n_clusters, random_state=random_state, n_init=n_init)),
        ]
    )
    labels = pipeline.fit_predict(features)
    unique_labels = np.unique(labels)
    silhouette = None
    if 1 < len(unique_labels) < len(features):
        scaled_values = pipeline.named_steps["scaler"].transform(features)
        silhouette = float(silhouette_score(scaled_values, labels))

    labeled = rfm_features.copy().reset_index(drop=True)
    labeled["cluster"] = labels.astype(int)
    profiles = labeled.groupby("cluster")[RFM_COLUMNS].agg(["count", "mean", "median"]).round(2)
    sizes = {int(label): int(count) for label, count in labeled["cluster"].value_counts().sort_index().items()}

    return SegmentationResult(
        labeled_clients=labeled,
        pipeline=pipeline,
        silhouette=silhouette,
        inertia=float(pipeline.named_steps["kmeans"].inertia_),
        cluster_sizes=sizes,
        profiles=profiles,
    )

