"""Leakage-safe grouped model validation."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from shopping_ai.modeling.registry import FEATURES, TARGET, create_predictor


@dataclass(slots=True)
class ValidationResult:
    model_name: str
    strategy: str
    fold_metrics: pd.DataFrame
    predictions: pd.DataFrame

    def summary(self) -> dict[str, float | str]:
        metrics = self.fold_metrics
        fold_mae = metrics["mae"].to_numpy()
        rng = np.random.default_rng(42)
        boot = np.array(
            [rng.choice(fold_mae, size=len(fold_mae), replace=True).mean() for _ in range(2000)]
        )
        return {
            "model": self.model_name,
            "strategy": self.strategy,
            "mae": float(metrics["mae"].mean()),
            "mae_std": float(metrics["mae"].std(ddof=1)),
            "mae_ci_low": float(np.quantile(boot, 0.025)),
            "mae_ci_high": float(np.quantile(boot, 0.975)),
            "rmse": float(metrics["rmse"].mean()),
            "r2": float(metrics["r2"].mean()),
            "smape": float(metrics["smape"].mean()),
            "bias": float(metrics["bias"].mean()),
        }


def _metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    denominator = np.abs(actual) + np.abs(predicted)
    smape = np.mean(np.where(denominator == 0, 0, 2 * np.abs(predicted - actual) / denominator))
    return {
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
        "r2": float(r2_score(actual, predicted)),
        "smape": float(smape),
        "bias": float(np.mean(predicted - actual)),
    }


def validate_grouped(frame: pd.DataFrame, model_name: str, group_column: str) -> ValidationResult:
    strategy = "leave_one_month_out" if group_column == "month_number" else "leave_one_store_out"
    fold_rows: list[dict] = []
    predictions: list[pd.DataFrame] = []
    for group in sorted(frame[group_column].unique()):
        train = frame[frame[group_column] != group]
        test = frame[frame[group_column] == group]
        model = create_predictor(model_name)
        model.fit(train[list(FEATURES)], train[TARGET])
        predicted = np.asarray(model.predict(test[list(FEATURES)]), dtype=float)
        actual = test[TARGET].to_numpy(dtype=float)
        fold_rows.append({"fold": str(group), **_metrics(actual, predicted)})
        fold_prediction = test[["store_id", "month_number", TARGET]].copy()
        fold_prediction["prediction"] = predicted
        fold_prediction["residual"] = actual - predicted
        fold_prediction["fold"] = str(group)
        fold_prediction["model"] = model_name
        fold_prediction["strategy"] = strategy
        predictions.append(fold_prediction)
    return ValidationResult(
        model_name=model_name,
        strategy=strategy,
        fold_metrics=pd.DataFrame(fold_rows),
        predictions=pd.concat(predictions, ignore_index=True),
    )


def validate_temporal(frame: pd.DataFrame, model_name: str) -> dict[str, float | str]:
    train = frame[frame["month_number"] <= 9]
    test = frame[frame["month_number"] >= 10]
    model = create_predictor(model_name)
    model.fit(train[list(FEATURES)], train[TARGET])
    predicted = np.asarray(model.predict(test[list(FEATURES)]), dtype=float)
    return {
        "strategy": "train_jan_sep_test_oct_dec",
        **_metrics(test[TARGET].to_numpy(), predicted),
    }
