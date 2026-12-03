"""Применение сохранённой MLP-модели к новым клиентским записям.

Входной CSV должен содержать признаки из инструкции docs/DL_EXPERIMENT_PLAN.md.
Столбец duration и целевой столбец y для прогноза не требуются.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.deep_learning import load_response_model, predict_response_probabilities  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Прогноз вероятности отклика клиента")
    parser.add_argument("input_csv", type=Path, help="CSV с признаками новых клиентов")
    parser.add_argument("--output", type=Path, default=ROOT / "exports" / "dl_experiment2" / "new_client_predictions.csv")
    parser.add_argument("--model", type=Path, default=ROOT / "models" / "model2.pt")
    parser.add_argument("--preprocessor", type=Path, default=ROOT / "models" / "preprocessor_model2.joblib")
    args = parser.parse_args()

    if not args.model.is_file() or not args.preprocessor.is_file():
        raise SystemExit("Модель не найдена. Сначала выполните scripts/train_response_model.py.")
    if not args.input_csv.is_file():
        raise SystemExit(f"Входной файл не найден: {args.input_csv}")

    data = pd.read_csv(args.input_csv, sep=None, engine="python")
    model, preprocessor, threshold, _ = load_response_model(args.model, args.preprocessor)
    probabilities = predict_response_probabilities(model, preprocessor, data)
    result = data.copy()
    result["response_probability"] = probabilities
    result["predicted_response"] = (probabilities >= threshold).astype(int)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.output, index=False, encoding="utf-8-sig")
    print(f"Обработано записей: {len(result)}")
    print(f"Порог классификации: {threshold:.2f}")
    print(f"Результат сохранён: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
