"""Подготовка данных и нейросетевая модель прогноза отклика на маркетинговое предложение.

Автор ВКР: Оськин Кирилл Николаевич.
Тема ВКР: «Разработка аналитического модуля для автоматизированного рабочего места маркетолога».

Эксперимент использует реальный открытый набор UCI Bank Marketing. Случайно
сгенерированные наблюдения для обучения модели не используются.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import joblib
import numpy as np
import pandas as pd
import torch
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

# В UCI Bank Marketing 16 входных признаков. duration исключён, так как
# продолжительность разговора становится известна уже после контакта и может
# привести к утечке информации при прогнозе до совершения звонка.
NUMERIC_COLUMNS = ["age", "balance", "day", "campaign", "pdays", "previous"]
CATEGORICAL_COLUMNS = [
    "job", "marital", "education", "default", "housing", "loan",
    "contact", "month", "poutcome",
]
FEATURE_COLUMNS = NUMERIC_COLUMNS + CATEGORICAL_COLUMNS
TARGET_COLUMN = "y"
REQUIRED_COLUMNS = set(FEATURE_COLUMNS + ["duration", TARGET_COLUMN])


@dataclass
class PreparedBankData:
    """Разделённые и преобразованные выборки для обучения нейросети."""

    x_train: np.ndarray
    y_train: np.ndarray
    x_validation: np.ndarray
    y_validation: np.ndarray
    x_test: np.ndarray
    y_test: np.ndarray
    preprocessor: ColumnTransformer
    feature_names: list[str]


class MarketingResponseMLP(nn.Module):
    """Полносвязная многослойная сеть для бинарной классификации отклика."""

    def __init__(self, input_size: int, hidden_sizes: Sequence[int] = (128, 64, 32), dropout: float = 0.25):
        super().__init__()
        if input_size < 1:
            raise ValueError("Размер входного вектора должен быть положительным.")
        if not hidden_sizes or any(size < 1 for size in hidden_sizes):
            raise ValueError("Каждый скрытый слой должен содержать хотя бы один нейрон.")
        if not 0 <= dropout < 1:
            raise ValueError("Dropout должен находиться в диапазоне [0, 1).")

        layers: list[nn.Module] = []
        previous_size = input_size
        for hidden_size in hidden_sizes:
            layers.extend([
                nn.Linear(previous_size, int(hidden_size)),
                nn.ReLU(),
                nn.Dropout(float(dropout)),
            ])
            previous_size = int(hidden_size)
        layers.append(nn.Linear(previous_size, 1))
        self.network = nn.Sequential(*layers)

    def forward(self, values: torch.Tensor) -> torch.Tensor:
        return self.network(values).squeeze(1)


def validate_bank_marketing_frame(frame: pd.DataFrame, *, require_full_dataset: bool = False) -> pd.DataFrame:
    """Проверяет структуру UCI-файла и приводит целевую переменную к 0/1."""
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise ValueError("Файл набора данных пуст или имеет неверный формат.")

    cleaned = frame.copy()
    cleaned.columns = [str(column).strip() for column in cleaned.columns]
    missing = sorted(REQUIRED_COLUMNS - set(cleaned.columns))
    if missing:
        raise ValueError("В наборе отсутствуют обязательные столбцы: " + ", ".join(missing))

    # Оставляем исходный набор целиком: дополнительные столбцы не участвуют в обучении.
    cleaned[TARGET_COLUMN] = cleaned[TARGET_COLUMN].astype(str).str.strip().str.casefold()
    unexpected = sorted(set(cleaned[TARGET_COLUMN].unique()) - {"yes", "no"})
    if unexpected:
        raise ValueError("В целевом столбце y обнаружены неизвестные значения: " + ", ".join(unexpected))

    for column in NUMERIC_COLUMNS + ["duration"]:
        cleaned[column] = pd.to_numeric(cleaned[column], errors="coerce")
    if cleaned[NUMERIC_COLUMNS].isna().all(axis=1).any():
        raise ValueError("Обнаружены строки без числовых признаков.")
    if require_full_dataset and len(cleaned) != 45211:
        raise ValueError(
            f"Ожидалось 45 211 записей из файла bank-full.csv, получено {len(cleaned)}. "
            "Проверьте, что выбран полный набор UCI Bank Marketing, а не сокращённая версия."
        )
    cleaned[TARGET_COLUMN] = cleaned[TARGET_COLUMN].map({"no": 0, "yes": 1}).astype("int64")
    return cleaned


def create_preprocessor() -> ColumnTransformer:
    """Создаёт преобразования: медианная импутация/стандартизация и one-hot-кодирование."""
    numeric_pipeline = Pipeline(steps=[
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ])
    categorical_pipeline = Pipeline(steps=[
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("encoder", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ])
    return ColumnTransformer(
        transformers=[
            ("numeric", numeric_pipeline, NUMERIC_COLUMNS),
            ("categorical", categorical_pipeline, CATEGORICAL_COLUMNS),
        ],
        remainder="drop",
        verbose_feature_names_out=False,
        sparse_threshold=0.0,
    )


def prepare_bank_marketing_data(
    frame: pd.DataFrame,
    *,
    random_state: int = 42,
    test_size: float = 0.2,
    validation_size: float = 0.2,
) -> PreparedBankData:
    """Готовит стратифицированные train/validation/test выборки без утечки препроцессинга."""
    data = validate_bank_marketing_frame(frame)
    if not 0 < test_size < 0.5 or not 0 < validation_size < 0.5:
        raise ValueError("Размеры тестовой и валидационной выборок должны находиться между 0 и 0.5.")

    x_all = data[FEATURE_COLUMNS].copy()
    y_all = data[TARGET_COLUMN].to_numpy(dtype=np.float32)
    x_train_validation, x_test, y_train_validation, y_test = train_test_split(
        x_all,
        y_all,
        test_size=test_size,
        random_state=random_state,
        stratify=y_all,
    )
    x_train, x_validation, y_train, y_validation = train_test_split(
        x_train_validation,
        y_train_validation,
        test_size=validation_size,
        random_state=random_state,
        stratify=y_train_validation,
    )

    preprocessor = create_preprocessor()
    x_train_array = np.asarray(preprocessor.fit_transform(x_train), dtype=np.float32)
    x_validation_array = np.asarray(preprocessor.transform(x_validation), dtype=np.float32)
    x_test_array = np.asarray(preprocessor.transform(x_test), dtype=np.float32)

    feature_names = [str(name) for name in preprocessor.get_feature_names_out()]
    return PreparedBankData(
        x_train=x_train_array,
        y_train=np.asarray(y_train, dtype=np.float32),
        x_validation=x_validation_array,
        y_validation=np.asarray(y_validation, dtype=np.float32),
        x_test=x_test_array,
        y_test=np.asarray(y_test, dtype=np.float32),
        preprocessor=preprocessor,
        feature_names=feature_names,
    )


def _predict_probabilities(model: MarketingResponseMLP, values: np.ndarray, batch_size: int = 2048) -> np.ndarray:
    """Получает вероятности положительного класса пакетами без вычисления градиентов."""
    model.eval()
    outputs: list[np.ndarray] = []
    with torch.no_grad():
        for start in range(0, len(values), batch_size):
            batch = torch.as_tensor(values[start:start + batch_size], dtype=torch.float32)
            logits = model(batch)
            outputs.append(torch.sigmoid(logits).cpu().numpy())
    return np.concatenate(outputs) if outputs else np.empty((0,), dtype=np.float32)


def select_f1_threshold(y_true: np.ndarray, probabilities: np.ndarray) -> float:
    """Выбирает порог по максимальному F1 только на валидационной выборке."""
    candidates = np.round(np.arange(0.10, 0.91, 0.01), 2)
    scores = [f1_score(y_true, (probabilities >= threshold).astype(int), zero_division=0) for threshold in candidates]
    return float(candidates[int(np.argmax(scores))])


def classification_metrics(y_true: np.ndarray, probabilities: np.ndarray, threshold: float) -> dict[str, float | list[list[int]]]:
    """Рассчитывает метрики бинарной классификации на независимой выборке."""
    predictions = (probabilities >= threshold).astype(int)
    metrics: dict[str, float | list[list[int]]] = {
        "accuracy": float(accuracy_score(y_true, predictions)),
        "precision": float(precision_score(y_true, predictions, zero_division=0)),
        "recall": float(recall_score(y_true, predictions, zero_division=0)),
        "f1": float(f1_score(y_true, predictions, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_true, probabilities)),
        "pr_auc": float(average_precision_score(y_true, probabilities)),
        "threshold": float(threshold),
        "confusion_matrix": confusion_matrix(y_true, predictions, labels=[0, 1]).tolist(),
    }
    return metrics


def train_response_model(
    prepared: PreparedBankData,
    *,
    hidden_sizes: Sequence[int] = (128, 64, 32),
    dropout: float = 0.25,
    learning_rate: float = 0.001,
    weight_decay: float = 0.0001,
    epochs: int = 60,
    batch_size: int = 512,
    patience: int = 8,
    random_state: int = 42,
) -> tuple[MarketingResponseMLP, pd.DataFrame, int]:
    """Обучает MLP с AdamW, взвешенной BCE и ранней остановкой."""
    if epochs < 1 or batch_size < 2 or patience < 1:
        raise ValueError("epochs, batch_size и patience должны быть положительными.")

    torch.manual_seed(random_state)
    np.random.seed(random_state)
    torch.set_num_threads(max(1, min(4, torch.get_num_threads())))

    model = MarketingResponseMLP(prepared.x_train.shape[1], hidden_sizes, dropout)
    positive_count = float(prepared.y_train.sum())
    negative_count = float(len(prepared.y_train) - positive_count)
    if positive_count == 0 or negative_count == 0:
        raise ValueError("В обучающей выборке должны присутствовать оба класса y.")
    positive_weight = torch.tensor([negative_count / positive_count], dtype=torch.float32)
    loss_function = nn.BCEWithLogitsLoss(pos_weight=positive_weight)
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=weight_decay)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode="min", factor=0.5, patience=3
    )

    train_dataset = TensorDataset(
        torch.as_tensor(prepared.x_train, dtype=torch.float32),
        torch.as_tensor(prepared.y_train, dtype=torch.float32),
    )
    loader_generator = torch.Generator().manual_seed(random_state)
    train_loader = DataLoader(
        train_dataset, batch_size=batch_size, shuffle=True, generator=loader_generator, num_workers=0
    )
    x_validation = torch.as_tensor(prepared.x_validation, dtype=torch.float32)
    y_validation = torch.as_tensor(prepared.y_validation, dtype=torch.float32)

    best_loss = float("inf")
    best_state: dict[str, torch.Tensor] | None = None
    best_epoch = 0
    wait = 0
    history: list[dict[str, float | int]] = []

    for epoch in range(1, epochs + 1):
        model.train()
        batch_losses: list[float] = []
        for batch_x, batch_y in train_loader:
            optimizer.zero_grad(set_to_none=True)
            logits = model(batch_x)
            loss = loss_function(logits, batch_y)
            loss.backward()
            optimizer.step()
            batch_losses.append(float(loss.detach().cpu().item()))

        model.eval()
        with torch.no_grad():
            validation_logits = model(x_validation)
            validation_loss = float(loss_function(validation_logits, y_validation).cpu().item())
        train_loss = float(np.mean(batch_losses)) if batch_losses else float("nan")
        scheduler.step(validation_loss)
        history.append({"epoch": epoch, "train_loss": train_loss, "validation_loss": validation_loss})

        if validation_loss < best_loss - 1e-5:
            best_loss = validation_loss
            best_state = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}
            best_epoch = epoch
            wait = 0
        else:
            wait += 1
            if wait >= patience:
                break

    if best_state is None:
        raise RuntimeError("Не удалось получить состояние обученной модели.")
    model.load_state_dict(best_state)
    model.eval()
    return model, pd.DataFrame(history), int(best_epoch)


def save_model_artifacts(
    model: MarketingResponseMLP,
    preprocessor: ColumnTransformer,
    *,
    threshold: float,
    metrics: dict[str, object],
    feature_names: list[str],
    model_path: str | Path,
    preprocessor_path: str | Path,
) -> None:
    """Сохраняет веса PyTorch в model.pt и препроцессор отдельно."""
    model_path = Path(model_path)
    preprocessor_path = Path(preprocessor_path)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    preprocessor_path.parent.mkdir(parents=True, exist_ok=True)
    checkpoint = {
        "state_dict": {key: value.detach().cpu() for key, value in model.state_dict().items()},
        "input_size": int(model.network[0].in_features),
        "hidden_sizes": [int(module.out_features) for module in model.network if isinstance(module, nn.Linear)][:-1],
        "dropout": next((float(module.p) for module in model.network if isinstance(module, nn.Dropout)), 0.0),
        "threshold": float(threshold),
        "feature_names": feature_names,
        "metrics": metrics,
        "author": "Оськин Кирилл Николаевич",
        "thesis_topic": "Разработка аналитического модуля для автоматизированного рабочего места маркетолога",
    }
    torch.save(checkpoint, model_path)
    joblib.dump(preprocessor, preprocessor_path)


def load_response_model(
    model_path: str | Path,
    preprocessor_path: str | Path,
) -> tuple[MarketingResponseMLP, ColumnTransformer, float, dict[str, object]]:
    """Загружает сохранённую модель и соответствующий ей препроцессор."""
    checkpoint = torch.load(Path(model_path), map_location="cpu", weights_only=True)
    model = MarketingResponseMLP(
        input_size=int(checkpoint["input_size"]),
        hidden_sizes=checkpoint["hidden_sizes"],
        dropout=float(checkpoint["dropout"]),
    )
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()
    preprocessor = joblib.load(Path(preprocessor_path))
    return model, preprocessor, float(checkpoint["threshold"]), checkpoint


def predict_response_probabilities(
    model: MarketingResponseMLP,
    preprocessor: ColumnTransformer,
    frame: pd.DataFrame,
) -> np.ndarray:
    """Возвращает вероятности отклика для новых клиентов; duration игнорируется."""
    missing = sorted(set(FEATURE_COLUMNS) - set(frame.columns))
    if missing:
        raise ValueError("Для прогноза не хватает столбцов: " + ", ".join(missing))
    prepared = frame[FEATURE_COLUMNS].copy()
    transformed = np.asarray(preprocessor.transform(prepared), dtype=np.float32)
    return _predict_probabilities(model, transformed)
