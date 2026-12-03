"""Структурные тесты компонентов MLP; на этих фикстурах не обучается исследовательская модель."""
from __future__ import annotations

import unittest

import pandas as pd
import torch

from app.services.deep_learning import (
    FEATURE_COLUMNS,
    MarketingResponseMLP,
    validate_bank_marketing_frame,
)


class DeepLearningStructureTests(unittest.TestCase):
    def _fixed_validation_rows(self) -> pd.DataFrame:
        # Небольшой фиксированный набор предназначен только для проверки схемы данных.
        # Он не используется для обучения, оценки или представления результатов модели.
        rows = []
        for index, target in enumerate(["no", "yes", "no", "yes"]):
            rows.append({
                "age": 35 + index,
                "job": "admin.",
                "marital": "married" if index % 2 == 0 else "single",
                "education": "secondary",
                "default": "no",
                "balance": 100 + index * 10,
                "housing": "yes" if index % 2 == 0 else "no",
                "loan": "no",
                "contact": "cellular",
                "day": 10 + index,
                "month": "may",
                "duration": 120 + index,
                "campaign": 1,
                "pdays": -1,
                "previous": 0,
                "poutcome": "unknown",
                "y": target,
            })
        return pd.DataFrame(rows)

    def test_dataset_target_is_mapped_and_post_contact_feature_is_not_used(self) -> None:
        data = validate_bank_marketing_frame(self._fixed_validation_rows())
        self.assertEqual(data["y"].tolist(), [0, 1, 0, 1])
        self.assertNotIn("duration", FEATURE_COLUMNS)

    def test_mlp_returns_one_logit_per_observation(self) -> None:
        model = MarketingResponseMLP(input_size=12, hidden_sizes=(8, 4), dropout=0.1)
        output = model(torch.zeros((5, 12), dtype=torch.float32))
        self.assertEqual(tuple(output.shape), (5,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
