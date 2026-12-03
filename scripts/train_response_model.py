"""Обучение MLP для прогноза отклика клиента на реальном наборе UCI Bank Marketing.

Запуск из корня проекта: python scripts/train_response_model.py
Данные не генерируются: если локального CSV нет, скрипт загружает оригинальный набор UCI.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from sklearn.dummy import DummyClassifier
from sklearn.metrics import ConfusionMatrixDisplay, RocCurveDisplay, PrecisionRecallDisplay
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.deep_learning import (  # noqa: E402
    classification_metrics,
    prepare_bank_marketing_data,
    save_model_artifacts,
    select_f1_threshold,
    train_response_model,
    validate_bank_marketing_frame,
    _predict_probabilities,
)
from scripts.download_bank_marketing import DEFAULT_OUTPUT, download_dataset  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Обучение MLP на UCI Bank Marketing")
    parser.add_argument("--data", type=Path, default=DEFAULT_OUTPUT, help="Путь к bank-full.csv")
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--batch-size", type=int, default=512)
    parser.add_argument("--learning-rate", type=float, default=0.001)
    parser.add_argument("--hidden-sizes", type=int, nargs="+", default=[128, 64, 32])
    parser.add_argument("--dropout", type=float, default=0.25)
    args = parser.parse_args()

    data_path = args.data
    if not data_path.exists():
        print("Локальный набор не найден. Загружаю официальный набор UCI Bank Marketing...")
        data_path = download_dataset(data_path)

    raw = pd.read_csv(data_path, sep=";")
    dataset = validate_bank_marketing_frame(raw, require_full_dataset=True)
    print(f"Загружено реальных записей: {len(dataset)}")
    print("Распределение целевого класса y:")
    print(dataset["y"].value_counts().rename(index={0: "no", 1: "yes"}).to_string())
    print("Признак duration исключён: на момент прогноза до контакта он неизвестен.")

    # Передаём исходную строковую метку y в препроцессор; validate выше нужен для проверки полноты.
    prepared = prepare_bank_marketing_data(raw)
    print(
        "Размеры выборок: "
        f"train={len(prepared.y_train)}, "
        f"validation={len(prepared.y_validation)}, test={len(prepared.y_test)}"
    )

    model, history, best_epoch = train_response_model(
        prepared,
        hidden_sizes=args.hidden_sizes,
        dropout=args.dropout,
        learning_rate=args.learning_rate,
        epochs=args.epochs,
        batch_size=args.batch_size,
    )
    validation_probabilities = _predict_probabilities(model, prepared.x_validation)
    threshold = select_f1_threshold(prepared.y_validation, validation_probabilities)
    test_probabilities = _predict_probabilities(model, prepared.x_test)
    test_metrics = classification_metrics(prepared.y_test, test_probabilities, threshold)

    # Базовый ориентир: предсказывать только наиболее частый класс.
    y_train_integer = prepared.y_train.astype(int)
    y_test_integer = prepared.y_test.astype(int)
    baseline = DummyClassifier(strategy="most_frequent")
    baseline.fit(np.zeros((len(y_train_integer), 1)), y_train_integer)
    baseline_predictions = baseline.predict(np.zeros((len(y_test_integer), 1)))
    from sklearn.metrics import accuracy_score as _accuracy_score, f1_score as _f1_score
    baseline_metrics = {
        "accuracy": float(_accuracy_score(y_test_integer, baseline_predictions)),
        "f1": float(_f1_score(y_test_integer, baseline_predictions, zero_division=0)),
    }

    models_dir = ROOT / "models"
    exports_dir = ROOT / "exports" / "dl_experiment"
    models_dir.mkdir(parents=True, exist_ok=True)
    exports_dir.mkdir(parents=True, exist_ok=True)
    metrics_bundle = {
        "dataset": "UCI Bank Marketing, bank-full.csv",
        "dataset_rows": int(len(dataset)),
        "features_used": len(prepared.feature_names),
        "excluded_feature": "duration",
        "architecture": [int(x) for x in args.hidden_sizes],
        "dropout": float(args.dropout),
        "optimizer": "AdamW",
        "loss": "BCEWithLogitsLoss с pos_weight",
        "best_epoch": int(best_epoch),
        "threshold_selected_on_validation": float(threshold),
        "baseline_test_metrics": baseline_metrics,
        "test_metrics": test_metrics,
    }
    (exports_dir / "metrics.json").write_text(
        json.dumps(metrics_bundle, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    history.to_csv(exports_dir / "training_history.csv", index=False, encoding="utf-8-sig")
    predictions = pd.DataFrame({
        "actual_y": y_test_integer,
        "predicted_probability": test_probabilities,
        "predicted_y": (test_probabilities >= threshold).astype(int),
    })
    predictions.to_csv(exports_dir / "test_predictions.csv", index=False, encoding="utf-8-sig")

    save_model_artifacts(
        model,
        prepared.preprocessor,
        threshold=threshold,
        metrics=metrics_bundle,
        feature_names=prepared.feature_names,
        model_path=ROOT / "model.pt",
        preprocessor_path=models_dir / "preprocessor.joblib",
    )

    # Визуализация динамики функции потерь на train и validation.
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(history["epoch"], history["train_loss"], label="Обучающая выборка")
    ax.plot(history["epoch"], history["validation_loss"], label="Валидационная выборка")
    ax.set_title("Изменение функции потерь по эпохам")
    ax.set_xlabel("Эпоха")
    ax.set_ylabel("BCE loss")
    ax.grid(True, alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(exports_dir / "training_history.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 5))
    ConfusionMatrixDisplay.from_predictions(
        y_test_integer,
        (test_probabilities >= threshold).astype(int),
        display_labels=["Нет отклика", "Есть отклик"],
        cmap="Blues",
        ax=ax,
        colorbar=False,
    )
    ax.set_title("Матрица ошибок на тестовой выборке")
    fig.tight_layout()
    fig.savefig(exports_dir / "confusion_matrix.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 5))
    RocCurveDisplay.from_predictions(y_test_integer, test_probabilities, ax=ax)
    ax.set_title("ROC-кривая на тестовой выборке")
    fig.tight_layout()
    fig.savefig(exports_dir / "roc_curve.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 5))
    PrecisionRecallDisplay.from_predictions(y_test_integer, test_probabilities, ax=ax)
    ax.set_title("Precision-Recall кривая на тестовой выборке")
    fig.tight_layout()
    fig.savefig(exports_dir / "precision_recall_curve.png", dpi=160)
    plt.close(fig)

    print("\nРезультаты на независимой тестовой выборке:")
    for key in ("accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc", "threshold"):
        print(f"{key}: {test_metrics[key]:.4f}")
    print(f"\nBaseline accuracy: {baseline_metrics['accuracy']:.4f}")
    print(f"Baseline F1: {baseline_metrics['f1']:.4f}")
    print(f"Лучшая эпоха: {int(best_epoch)}")
    print("Модель сохранена: model.pt")
    print(f"Артефакты эксперимента: {exports_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
