"""Сравнение моделей для прогноза отклика на маркетинговое предложение.

Автор: Оськин Кирилл Николаевич.
Тема: «Разработка аналитического модуля для автоматизированного рабочего места маркетолога».

Используется оригинальный открытый набор UCI Bank Marketing. Случайные записи
не генерируются. Настройка моделей выполняется на валидационной выборке;
тестовая выборка применяется только после выбора конфигурации.
"""
from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    ConfusionMatrixDisplay, PrecisionRecallDisplay, RocCurveDisplay,
    accuracy_score, average_precision_score, confusion_matrix, f1_score,
    precision_score, recall_score, roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.deep_learning import MarketingResponseMLP, load_response_model, predict_response_probabilities
from scripts.download_bank_marketing import DEFAULT_OUTPUT, download_dataset

SEED = 42
NUMERIC_COLUMNS = ["age", "balance", "day", "campaign", "pdays", "previous"]
CATEGORICAL_COLUMNS = [
    "job", "marital", "education", "default", "housing", "loan",
    "contact", "month", "poutcome",
]
FEATURE_COLUMNS = NUMERIC_COLUMNS + CATEGORICAL_COLUMNS


def best_f1_threshold(y_true: np.ndarray, probabilities: np.ndarray) -> tuple[float, float]:
    """Подбирает порог по F1 только на валидационной выборке."""
    thresholds = np.round(np.arange(0.05, 0.951, 0.01), 2)
    scores = [f1_score(y_true, probabilities >= value, zero_division=0) for value in thresholds]
    best_index = int(np.argmax(scores))
    return float(thresholds[best_index]), float(scores[best_index])


def calculate_metrics(y_true: np.ndarray, probabilities: np.ndarray, threshold: float) -> dict:
    predictions = (probabilities >= threshold).astype(int)
    return {
        "threshold": float(threshold),
        "accuracy": float(accuracy_score(y_true, predictions)),
        "precision": float(precision_score(y_true, predictions, zero_division=0)),
        "recall": float(recall_score(y_true, predictions, zero_division=0)),
        "f1": float(f1_score(y_true, predictions, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_true, probabilities)),
        "pr_auc": float(average_precision_score(y_true, probabilities)),
        "confusion_matrix": confusion_matrix(y_true, predictions, labels=[0, 1]).tolist(),
    }


def train_candidate(
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_validation: np.ndarray,
    y_validation: np.ndarray,
    *,
    positive_weight_factor: float,
    hidden_sizes: tuple[int, ...] = (128, 64, 32),
    dropout: float = 0.35,
    learning_rate: float = 0.0007,
    weight_decay: float = 0.0005,
    max_epochs: int = 50,
    patience: int = 8,
) -> dict:
    """Обучает вариант MLP и возвращает лучший чекпойнт по validation BCE."""
    torch.manual_seed(SEED)
    np.random.seed(SEED)
    torch.set_num_threads(max(1, min(4, torch.get_num_threads())))

    model = MarketingResponseMLP(
        input_size=x_train.shape[1], hidden_sizes=hidden_sizes, dropout=dropout
    )
    positive_count = float(y_train.sum())
    negative_count = float(len(y_train) - positive_count)
    base_weight = negative_count / positive_count
    positive_weight = torch.tensor(
        [base_weight * positive_weight_factor], dtype=torch.float32
    )
    loss_function = nn.BCEWithLogitsLoss(pos_weight=positive_weight)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=learning_rate, weight_decay=weight_decay
    )
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode="min", factor=0.5, patience=3
    )

    train_dataset = TensorDataset(
        torch.as_tensor(x_train, dtype=torch.float32),
        torch.as_tensor(y_train, dtype=torch.float32),
    )
    generator = torch.Generator().manual_seed(SEED)
    loader = DataLoader(
        train_dataset, batch_size=512, shuffle=True, generator=generator, num_workers=0
    )
    x_val_tensor = torch.as_tensor(x_validation, dtype=torch.float32)
    y_val_tensor = torch.as_tensor(y_validation, dtype=torch.float32)

    best_loss = float("inf")
    best_state = None
    best_epoch = 0
    waiting = 0
    history = []
    start_time = time.time()

    for epoch in range(1, max_epochs + 1):
        model.train()
        batch_losses = []
        for batch_x, batch_y in loader:
            optimizer.zero_grad(set_to_none=True)
            logits = model(batch_x)
            loss = loss_function(logits, batch_y)
            loss.backward()
            optimizer.step()
            batch_losses.append(float(loss.detach().cpu()))

        model.eval()
        with torch.no_grad():
            validation_loss = float(loss_function(model(x_val_tensor), y_val_tensor).cpu())
        train_loss = float(np.mean(batch_losses))
        scheduler.step(validation_loss)
        history.append({
            "epoch": epoch,
            "train_loss": train_loss,
            "validation_loss": validation_loss,
        })

        if validation_loss < best_loss - 1e-5:
            best_loss = validation_loss
            best_state = {
                name: value.detach().cpu().clone()
                for name, value in model.state_dict().items()
            }
            best_epoch = epoch
            waiting = 0
        else:
            waiting += 1
            if waiting >= patience:
                break

    if best_state is None:
        raise RuntimeError("Не удалось сохранить лучшее состояние MLP.")
    model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        validation_probabilities = torch.sigmoid(
            model(torch.as_tensor(x_validation, dtype=torch.float32))
        ).cpu().numpy()

    threshold, validation_f1 = best_f1_threshold(y_validation, validation_probabilities)
    return {
        "model": model,
        "validation_probabilities": validation_probabilities,
        "threshold": threshold,
        "validation_f1": validation_f1,
        "best_epoch": best_epoch,
        "epochs_run": len(history),
        "history": pd.DataFrame(history),
        "seconds": time.time() - start_time,
        "hidden_sizes": list(hidden_sizes),
        "dropout": dropout,
        "positive_weight_factor": positive_weight_factor,
        "learning_rate": learning_rate,
        "weight_decay": weight_decay,
    }


def main() -> None:
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)

    data_path = DEFAULT_OUTPUT
    if not data_path.exists():
        print("Оригинальный UCI Bank Marketing не найден — загружаю источник UCI.")
        data_path = download_dataset(data_path)

    raw = pd.read_csv(data_path, sep=";")
    if len(raw) != 45211 or not set(raw["y"].unique()).issubset({"yes", "no"}):
        raise ValueError("Ожидался оригинальный полный набор UCI bank-full.csv (45 211 строк).")

    x_all = raw[FEATURE_COLUMNS].copy()
    y_all = raw["y"].map({"no": 0, "yes": 1}).astype("int64").to_numpy()
    x_train_validation, x_test, y_train_validation, y_test = train_test_split(
        x_all, y_all, test_size=0.20, random_state=SEED, stratify=y_all
    )
    x_train, x_validation, y_train, y_validation = train_test_split(
        x_train_validation, y_train_validation, test_size=0.20,
        random_state=SEED, stratify=y_train_validation
    )

    numeric_pipeline = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ])
    categorical_pipeline = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("encoder", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ])
    preprocessor = ColumnTransformer([
        ("numeric", numeric_pipeline, NUMERIC_COLUMNS),
        ("categorical", categorical_pipeline, CATEGORICAL_COLUMNS),
    ], remainder="drop", sparse_threshold=0.0)

    x_train_t = np.asarray(preprocessor.fit_transform(x_train), dtype=np.float32)
    x_validation_t = np.asarray(preprocessor.transform(x_validation), dtype=np.float32)
    x_test_t = np.asarray(preprocessor.transform(x_test), dtype=np.float32)

    print(f"Датасет: {len(raw):,} строк; train={len(y_train):,}; "
          f"validation={len(y_validation):,}; test={len(y_test):,}")
    print(f"Признаки после кодирования: {x_train_t.shape[1]}. duration исключён.")
    print(f"Доля положительного класса в train: {y_train.mean():.4f}")

    # Сравнение конфигураций проводится по validation F1. Тест не участвует в выборе.
    configs = [
        {"name": "MLP_128_64_32_posweight_0.50", "factor": 0.50,
         "hidden": (128, 64, 32), "dropout": 0.35, "lr": 0.0007, "wd": 0.0005},
        {"name": "MLP_128_64_32_posweight_0.75", "factor": 0.75,
         "hidden": (128, 64, 32), "dropout": 0.35, "lr": 0.0007, "wd": 0.0005},
        {"name": "MLP_64_32_compact", "factor": 0.75,
         "hidden": (64, 32), "dropout": 0.40, "lr": 0.0007, "wd": 0.0010},
    ]
    candidates = []
    for config in configs:
        print("Обучение:", config["name"])
        result = train_candidate(
            x_train_t, y_train, x_validation_t, y_validation,
            positive_weight_factor=config["factor"], hidden_sizes=config["hidden"],
            dropout=config["dropout"], learning_rate=config["lr"],
            weight_decay=config["wd"],
        )
        result["name"] = config["name"]
        candidates.append(result)
        print(f"  validation F1={result['validation_f1']:.4f}; "
              f"threshold={result['threshold']:.2f}; best epoch={result['best_epoch']}")

    selected = max(candidates, key=lambda item: item["validation_f1"])
    print("Выбрана по validation F1:", selected["name"])

    # Теперь, после выбора конфигурации, выполняется итоговая оценка на test.
    selected_model = selected["model"]
    selected_model.eval()
    with torch.no_grad():
        test_probabilities = torch.sigmoid(
            selected_model(torch.as_tensor(x_test_t, dtype=torch.float32))
        ).cpu().numpy()
    selected_metrics = calculate_metrics(y_test, test_probabilities, selected["threshold"])

    # Сравнительная логистическая регрессия: порог также выбран только на validation.
    logistic = LogisticRegression(
        max_iter=1500, class_weight="balanced", C=0.5,
        solver="lbfgs", random_state=SEED
    )
    logistic.fit(x_train_t, y_train)
    logistic_val_prob = logistic.predict_proba(x_validation_t)[:, 1]
    logistic_threshold, logistic_val_f1 = best_f1_threshold(y_validation, logistic_val_prob)
    logistic_test_prob = logistic.predict_proba(x_test_t)[:, 1]
    logistic_metrics = calculate_metrics(y_test, logistic_test_prob, logistic_threshold)

    dummy = DummyClassifier(strategy="most_frequent")
    dummy.fit(np.zeros((len(y_train), 1)), y_train)
    dummy_pred = dummy.predict(np.zeros((len(y_test), 1)))
    dummy_metrics = {
        "accuracy": float(accuracy_score(y_test, dummy_pred)),
        "precision": float(precision_score(y_test, dummy_pred, zero_division=0)),
        "recall": float(recall_score(y_test, dummy_pred, zero_division=0)),
        "f1": float(f1_score(y_test, dummy_pred, zero_division=0)),
    }

    previous_metrics_path = ROOT / "exports" / "dl_experiment" / "metrics.json"
    if previous_metrics_path.exists():
        previous = json.loads(previous_metrics_path.read_text(encoding="utf-8"))
        old_test = previous.get("test_metrics", previous)
    else:
        old_test = {
            "accuracy": 0.8635408603339599, "precision": 0.43167701863354035,
            "recall": 0.5255198487712666, "f1": 0.473998294970162,
            "roc_auc": 0.7933060925909048, "pr_auc": 0.43966745846938105,
            "threshold": 0.65,
        }

    output_dir = ROOT / "exports" / "dl_experiment2"
    models_dir = ROOT / "models"
    output_dir.mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)

    selection_table = pd.DataFrame([
        {
            "model": item["name"],
            "validation_f1": item["validation_f1"],
            "validation_threshold": item["threshold"],
            "best_epoch": item["best_epoch"],
            "epochs_run": item["epochs_run"],
            "architecture": "-".join(map(str, item["hidden_sizes"])),
            "dropout": item["dropout"],
            "positive_weight_factor": item["positive_weight_factor"],
        }
        for item in candidates
    ]).sort_values("validation_f1", ascending=False)
    selection_table.to_csv(output_dir / "validation_model_selection.csv", index=False, encoding="utf-8-sig")

    comparison_rows = [
        {"model": "Dummy majority class", **dummy_metrics},
        {"model": "Logistic Regression balanced", **{k: v for k, v in logistic_metrics.items() if k != "confusion_matrix"}},
        {"model": "MLP experiment 1", **{k: old_test[k] for k in ("accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc")}},
        {"model": "MLP experiment 2 (selected)", **{k: selected_metrics[k] for k in ("accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc")}},
    ]
    pd.DataFrame(comparison_rows).to_csv(output_dir / "test_model_comparison.csv", index=False, encoding="utf-8-sig")
    selected["history"].to_csv(output_dir / "training_history.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame({
        "actual_y": y_test,
        "probability": test_probabilities,
        "predicted_y": (test_probabilities >= selected["threshold"]).astype(int),
    }).to_csv(output_dir / "test_predictions.csv", index=False, encoding="utf-8-sig")

    metrics_bundle = {
        "dataset": "UCI Bank Marketing, bank-full.csv",
        "dataset_rows": int(len(raw)),
        "train_rows": int(len(y_train)),
        "validation_rows": int(len(y_validation)),
        "test_rows": int(len(y_test)),
        "target_positive_rate": float(y_all.mean()),
        "feature_count_after_encoding": int(x_train_t.shape[1]),
        "features_used": FEATURE_COLUMNS,
        "excluded_feature": "duration",
        "split": "stratified 64% train / 16% validation / 20% test; random_state=42",
        "selection_rule": "MLP architecture and class-weight factor selected by validation F1; test set used after selection.",
        "selected_configuration": {
            "name": selected["name"],
            "hidden_sizes": selected["hidden_sizes"],
            "dropout": selected["dropout"],
            "positive_weight_factor": selected["positive_weight_factor"],
            "positive_weight_used": float((len(y_train) - y_train.sum()) / y_train.sum() * selected["positive_weight_factor"]),
            "learning_rate": selected["learning_rate"],
            "weight_decay": selected["weight_decay"],
            "best_epoch": selected["best_epoch"],
            "epochs_run": selected["epochs_run"],
            "threshold_selected_on_validation": selected["threshold"],
            "validation_f1": selected["validation_f1"],
        },
        "selected_model_test_metrics": selected_metrics,
        "logistic_regression_test_metrics": logistic_metrics,
        "dummy_majority_test_metrics": dummy_metrics,
        "experiment1_test_metrics": old_test,
        "validation_candidate_results": selection_table.to_dict(orient="records"),
    }
    (output_dir / "metrics.json").write_text(json.dumps(metrics_bundle, ensure_ascii=False, indent=2), encoding="utf-8")

    # Сохранение модели в формате, совместимом с загрузчиком приложения.
    model_path = models_dir / "model2.pt"
    checkpoint = {
        "state_dict": {key: value.detach().cpu() for key, value in selected_model.state_dict().items()},
        "input_size": int(x_train_t.shape[1]),
        "hidden_sizes": selected["hidden_sizes"],
        "dropout": float(selected["dropout"]),
        "threshold": float(selected["threshold"]),
        "feature_names": [str(name) for name in preprocessor.get_feature_names_out()],
        "metrics": selected_metrics,
        "author": "Оськин Кирилл Николаевич",
        "thesis_topic": "Разработка аналитического модуля для автоматизированного рабочего места маркетолога",
        "experiment": "Experiment 2; MLP configuration selected on validation F1",
    }
    torch.save(checkpoint, model_path)
    joblib.dump(preprocessor, models_dir / "preprocessor_model2.joblib")

    # Проверяем, что сохранённая модель действительно загружается штатным сервисом.
    restored_model, restored_preprocessor, restored_threshold, restored_meta = load_response_model(
        model_path, models_dir / "preprocessor_model2.joblib"
    )
    test_sample = raw.iloc[:5][FEATURE_COLUMNS].copy()
    restored_probabilities = predict_response_probabilities(
        restored_model, restored_preprocessor, test_sample
    )
    if len(restored_probabilities) != 5 or not np.isfinite(restored_probabilities).all():
        raise RuntimeError("Проверка загрузки модели и инференса не пройдена.")
    (output_dir / "model_load_test.json").write_text(json.dumps({
        "loaded": True,
        "threshold": restored_threshold,
        "sample_predictions": restored_probabilities.tolist(),
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # График обучения лучшей по validation модели.
    history = selected["history"]
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(history["epoch"], history["train_loss"], label="Train loss")
    ax.plot(history["epoch"], history["validation_loss"], label="Validation loss")
    ax.set_title("Эксперимент 2: динамика функции потерь")
    ax.set_xlabel("Эпоха")
    ax.set_ylabel("BCE loss")
    ax.grid(True, alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "training_history.png", dpi=160)
    plt.close(fig)

    predictions = (test_probabilities >= selected["threshold"]).astype(int)
    fig, ax = plt.subplots(figsize=(6, 5))
    ConfusionMatrixDisplay.from_predictions(
        y_test, predictions, display_labels=["Нет отклика", "Есть отклик"], ax=ax, colorbar=False
    )
    ax.set_title("Эксперимент 2: матрица ошибок")
    fig.tight_layout()
    fig.savefig(output_dir / "confusion_matrix.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 5))
    RocCurveDisplay.from_predictions(y_test, test_probabilities, ax=ax)
    ax.set_title("Эксперимент 2: ROC-кривая")
    fig.tight_layout()
    fig.savefig(output_dir / "roc_curve.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 5))
    PrecisionRecallDisplay.from_predictions(y_test, test_probabilities, ax=ax)
    ax.set_title("Эксперимент 2: Precision-Recall кривая")
    fig.tight_layout()
    fig.savefig(output_dir / "precision_recall_curve.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 5))
    labels = ["MLP 1", "MLP 2", "LogReg"]
    f1_values = [old_test["f1"], selected_metrics["f1"], logistic_metrics["f1"]]
    ax.bar(labels, f1_values)
    ax.set_ylim(0, max(f1_values) * 1.2)
    ax.set_ylabel("F1-score")
    ax.set_title("Сравнение F1-score на тестовой выборке")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(output_dir / "model_comparison.png", dpi=160)
    plt.close(fig)

    print("\nИтоговые результаты второй MLP на тесте:")
    for name in ("accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc", "threshold"):
        print(f"{name}: {selected_metrics[name]:.4f}")
    print("Сравнение с первым экспериментом:")
    print(f"F1: {old_test['f1']:.4f} -> {selected_metrics['f1']:.4f}")
    print(f"ROC-AUC: {old_test['roc_auc']:.4f} -> {selected_metrics['roc_auc']:.4f}")
    print(f"PR-AUC: {old_test['pr_auc']:.4f} -> {selected_metrics['pr_auc']:.4f}")
    print("Сохранена совместимая модель:", model_path)
    print("Результаты:", output_dir)


if __name__ == "__main__":
    main()
