"""Leakage-safe grouped model validation."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from shopping_ai.modeling.registry import FEATURES, TARGET, create_predictor

HISTORY_FEATURES = (
    "sales_lag1",
    "visitor_flow_lag1",
    "visitor_flow_rolling_3",
    "visitor_flow_growth_lag1",
)


@dataclass(slots=True)
class ValidationResult:
    model_name: str
    strategy: str
    fold_metrics: pd.DataFrame
    predictions: pd.DataFrame

    def summary(self) -> dict[str, float | str]:
        metrics = self.fold_metrics
        residuals = self.predictions["residual"].to_numpy(dtype=float)
        actual = self.predictions[TARGET].to_numpy(dtype=float)
        predicted = self.predictions["prediction"].to_numpy(dtype=float)
        pooled_mae = float(np.mean(np.abs(residuals)))
        pooled_rmse = float(np.sqrt(np.mean(np.square(residuals))))
        denominator = np.abs(actual) + np.abs(predicted)
        rng = np.random.default_rng(42)
        fold_ids = self.predictions["fold"].unique()
        bootstrap_metrics = []
        for _ in range(2000):
            sampled = rng.choice(fold_ids, size=len(fold_ids), replace=True)
            sample_residuals = np.concatenate(
                [
                    self.predictions.loc[self.predictions["fold"] == fold, "residual"].to_numpy()
                    for fold in sampled
                ]
            )
            bootstrap_metrics.append(
                (np.mean(np.abs(sample_residuals)), np.sqrt(np.mean(np.square(sample_residuals))))
            )
        bootstrap_metrics = np.asarray(bootstrap_metrics)
        return {
            "model": self.model_name,
            "strategy": self.strategy,
            "mae": pooled_mae,
            "mean_fold_mae": float(metrics["mae"].mean()),
            "mae_std": float(metrics["mae"].std(ddof=1)),
            "mae_ci_low": float(np.quantile(bootstrap_metrics[:, 0], 0.025)),
            "mae_ci_high": float(np.quantile(bootstrap_metrics[:, 0], 0.975)),
            "rmse": pooled_rmse,
            "mean_fold_rmse": float(metrics["rmse"].mean()),
            "rmse_std": float(metrics["rmse"].std(ddof=1)),
            "rmse_ci_low": float(np.quantile(bootstrap_metrics[:, 1], 0.025)),
            "rmse_ci_high": float(np.quantile(bootstrap_metrics[:, 1], 0.975)),
            "r2": float(r2_score(actual, predicted)),
            "smape": float(
                np.mean(np.where(denominator == 0, 0, 2 * np.abs(predicted - actual) / denominator))
            ),
            "bias": float(np.mean(predicted - actual)),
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


def validate_rolling_origin(
    frame: pd.DataFrame,
    model_name: str,
    min_train_month: int = 3,
    max_test_month: int = 9,
) -> ValidationResult:
    """Forecast each remaining month using only strictly earlier observations."""
    fold_rows: list[dict] = []
    predictions: list[pd.DataFrame] = []
    for month in sorted(frame["month_number"].unique()):
        if month <= min_train_month or month > max_test_month:
            continue
        train = frame[frame["month_number"] < month]
        test = frame[frame["month_number"] == month]
        model = create_predictor(model_name)
        model.fit(train[list(FEATURES)], train[TARGET])
        predicted = np.asarray(model.predict(test[list(FEATURES)]), dtype=float)
        actual = test[TARGET].to_numpy(dtype=float)
        fold_rows.append({"fold": str(month), **_metrics(actual, predicted)})
        fold_prediction = test[["store_id", "month_number", TARGET]].copy()
        fold_prediction["prediction"] = predicted
        fold_prediction["residual"] = actual - predicted
        fold_prediction["fold"] = str(month)
        fold_prediction["model"] = model_name
        fold_prediction["strategy"] = "rolling_origin"
        predictions.append(fold_prediction)
    return ValidationResult(
        model_name=model_name,
        strategy="rolling_origin",
        fold_metrics=pd.DataFrame(fold_rows),
        predictions=pd.concat(predictions, ignore_index=True),
    )


def _validate_store_transfer(
    frame: pd.DataFrame,
    model_name: str,
    *,
    train_through_month: int,
    include_store_history: bool,
) -> ValidationResult:
    fold_rows: list[dict] = []
    predictions: list[pd.DataFrame] = []
    for store_id in sorted(frame["store_id"].unique()):
        train = frame[
            (frame["store_id"] != store_id)
            & (frame["month_number"] <= train_through_month)
        ]
        test = frame[
            (frame["store_id"] == store_id)
            & (frame["month_number"] > train_through_month)
        ].copy()
        if not include_store_history:
            test.loc[:, list(HISTORY_FEATURES)] = np.nan
        model = create_predictor(model_name)
        model.fit(train[list(FEATURES)], train[TARGET])
        predicted = np.asarray(model.predict(test[list(FEATURES)]), dtype=float)
        actual = test[TARGET].to_numpy(dtype=float)
        fold_rows.append({"fold": str(store_id), **_metrics(actual, predicted)})
        fold_prediction = test[["store_id", "month_number", TARGET]].copy()
        fold_prediction["prediction"] = predicted
        fold_prediction["residual"] = actual - predicted
        fold_prediction["fold"] = str(store_id)
        fold_prediction["model"] = model_name
        strategy = "unseen_store_with_history_q4" if include_store_history else "cold_start_q4"
        fold_prediction["strategy"] = strategy
        predictions.append(fold_prediction)
    return ValidationResult(
        model_name=model_name,
        strategy=strategy,
        fold_metrics=pd.DataFrame(fold_rows),
        predictions=pd.concat(predictions, ignore_index=True),
    )


def validate_unseen_store_with_history(
    frame: pd.DataFrame, model_name: str, train_through_month: int = 9
) -> ValidationResult:
    """Hold out store identity while retaining its operational history as known inputs."""
    return _validate_store_transfer(
        frame,
        model_name,
        train_through_month=train_through_month,
        include_store_history=True,
    )


def validate_cold_start(
    frame: pd.DataFrame, model_name: str, train_through_month: int = 9
) -> ValidationResult:
    """Forecast a store absent from training and without store-specific history."""
    return _validate_store_transfer(
        frame,
        model_name,
        train_through_month=train_through_month,
        include_store_history=False,
    )


def validate_temporal(
    frame: pd.DataFrame,
    model_name: str,
    residual_interval: tuple[float, float] | None = None,
) -> dict[str, float | str]:
    train = frame[frame["month_number"] <= 9]
    test = frame[frame["month_number"] >= 10]
    model = create_predictor(model_name)
    model.fit(train[list(FEATURES)], train[TARGET])
    predicted = np.asarray(model.predict(test[list(FEATURES)]), dtype=float)
    actual = test[TARGET].to_numpy(dtype=float)
    summary: dict[str, float | str] = {
        "strategy": "train_jan_sep_test_oct_dec",
        **_metrics(actual, predicted),
    }
    if residual_interval is not None:
        low, high = residual_interval
        holdout_residuals = actual - predicted
        summary["residual_band_coverage"] = float(
            np.mean((holdout_residuals >= low) & (holdout_residuals <= high))
        )
    return summary


def paired_rmse_fold_bootstrap(
    champion: ValidationResult,
    challenger: ValidationResult,
    n_boot: int = 2000,
    seed: int = 42,
) -> dict[str, float]:
    """Fold-level paired bootstrap of the pooled-RMSE difference (champion minus challenger).

    Both results must come from the same folds so per-prediction errors stay paired.
    """
    keys = ["fold", "store_id", "month_number"]
    merged = champion.predictions[keys + ["residual"]].merge(
        challenger.predictions[keys + ["residual"]], on=keys, suffixes=("_a", "_b")
    )
    grouped = {fold: part for fold, part in merged.groupby("fold")}
    folds = np.array(sorted(grouped))
    rng = np.random.default_rng(seed)
    diffs = np.empty(n_boot)
    for index in range(n_boot):
        sample = pd.concat(
            [grouped[fold] for fold in rng.choice(folds, size=len(folds), replace=True)],
            ignore_index=True,
        )
        diffs[index] = float(
            np.sqrt(np.mean(sample["residual_a"] ** 2))
            - np.sqrt(np.mean(sample["residual_b"] ** 2))
        )
    return {
        "rmse_diff_mean": float(diffs.mean()),
        "rmse_diff_ci_low": float(np.quantile(diffs, 0.025)),
        "rmse_diff_ci_high": float(np.quantile(diffs, 0.975)),
        "prob_champion_better": float(np.mean(diffs < 0)),
    }
