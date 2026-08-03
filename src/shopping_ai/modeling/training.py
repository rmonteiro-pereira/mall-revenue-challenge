"""Train, compare and publish the champion model."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from catboost import Pool
from sklearn.inspection import permutation_importance

from shopping_ai.modeling.registry import FEATURES, PREDICTOR_REGISTRY, TARGET, create_predictor
from shopping_ai.modeling.validation import validate_grouped, validate_temporal
from shopping_ai.observability import get_logger, new_id
from shopping_ai.settings import Settings, load_settings

SIMPLICITY_RANK = {"bayesian_ridge": 1, "gam": 2, "catboost": 3, "dummy": 99}


def _select_champion(leaderboard: pd.DataFrame, tolerance: float = 0.01) -> str:
    candidates = leaderboard[leaderboard["model"] != "dummy"].sort_values("mae")
    best_mae = float(candidates.iloc[0]["mae"])
    comparable = candidates[candidates["mae"] <= best_mae * (1 + tolerance)].copy()
    comparable["simplicity"] = comparable["model"].map(SIMPLICITY_RANK)
    return str(comparable.sort_values(["simplicity", "mae"]).iloc[0]["model"])


def train_models(settings: Settings | None = None) -> dict[str, Path | str]:
    settings = settings or load_settings()
    source = settings.gold_dir / "model_features.parquet"
    if not source.exists():
        raise FileNotFoundError("Model features not found. Run `shopping pipeline` first.")
    frame = pd.read_parquet(source)
    run_id = new_id("train")
    logger = get_logger("shopping_ai.training").bind(experiment_run_id=run_id)
    logger.info("training_started", candidates=list(PREDICTOR_REGISTRY))

    primary_results = [
        validate_grouped(frame, model_name, "month_number") for model_name in PREDICTOR_REGISTRY
    ]
    leaderboard = pd.DataFrame(result.summary() for result in primary_results).sort_values("mae")
    stress_results = {
        model_name: validate_grouped(frame, model_name, "store_id")
        for model_name in PREDICTOR_REGISTRY
    }
    stress_summary = pd.DataFrame(result.summary() for result in stress_results.values())
    stress_summary = stress_summary.rename(
        columns={
            column: f"loso_{column}"
            for column in stress_summary.columns
            if column not in {"model", "strategy"}
        }
    ).drop(columns="strategy")
    leaderboard = leaderboard.merge(stress_summary, on="model", how="left")
    champion_name = _select_champion(leaderboard)
    champion = create_predictor(champion_name)
    champion.fit(frame[list(FEATURES)], frame[TARGET])
    champion_validation = next(
        result for result in primary_results if result.model_name == champion_name
    )
    residuals = champion_validation.predictions["residual"].to_numpy()
    interval = [float(np.quantile(residuals, 0.025)), float(np.quantile(residuals, 0.975))]

    output = settings.artifacts_dir / "models"
    output.mkdir(parents=True, exist_ok=True)
    leaderboard_path = output / "model_leaderboard.csv"
    predictions_path = output / "validation_predictions.parquet"
    model_path = output / "champion_model.joblib"
    metadata_path = output / "champion_metadata.json"
    importance_path = output / "feature_importance.csv"
    shap_path = output / "catboost_shap_summary.csv"
    leaderboard.to_csv(leaderboard_path, index=False)
    all_predictions = pd.concat(
        [result.predictions for result in primary_results], ignore_index=True
    )
    model_version = f"{champion_name}-{run_id}"
    all_predictions["model_version"] = model_version
    all_predictions.to_parquet(predictions_path, index=False)
    all_predictions.to_parquet(settings.gold_dir / "predictions.parquet", index=False)
    joblib.dump(champion, model_path)
    temporal = validate_temporal(frame, champion_name)
    metadata = {
        "model_name": champion_name,
        "model_version": model_version,
        "trained_at": datetime.now(UTC).isoformat(),
        "features": list(FEATURES),
        "target": TARGET,
        "validation": "leave_one_month_out",
        "selection_rule": "Lowest MAE; prefer simpler model when within 1% of the best.",
        "residual_interval_95": interval,
        "temporal_stress_test": temporal,
        "limitations": [
            "One annual cycle does not support robust long-horizon forecasting.",
            "Month and event are perfectly confounded.",
            "Scenario differences are associative, not guaranteed causal effects.",
        ],
    }
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    importance = permutation_importance(
        champion,
        frame[list(FEATURES)],
        frame[TARGET],
        n_repeats=30,
        random_state=42,
        scoring="neg_mean_absolute_error",
    )
    importance_frame = pd.DataFrame(
        {
            "feature": FEATURES,
            "importance_mean": importance.importances_mean,
            "importance_std": importance.importances_std,
        }
    ).sort_values("importance_mean", ascending=False)
    importance_frame.to_csv(importance_path, index=False)
    importance_frame.to_parquet(settings.gold_dir / "explanations.parquet", index=False)

    catboost = create_predictor("catboost")
    catboost.fit(frame[list(FEATURES)], frame[TARGET])
    shap_values = catboost.get_feature_importance(
        Pool(
            frame[list(FEATURES)],
            label=frame[TARGET],
            cat_features=["store_id", "event_group"],
        ),
        type="ShapValues",
    )
    pd.DataFrame(
        {
            "feature": FEATURES,
            "mean_absolute_shap": np.abs(shap_values[:, :-1]).mean(axis=0),
        }
    ).sort_values("mean_absolute_shap", ascending=False).to_csv(shap_path, index=False)

    champion_rows = champion_validation.predictions[
        ["store_id", "month_number", "prediction", "residual"]
    ].rename(columns={"prediction": "predicted_sales_per_sqm"})
    dashboard_path = settings.gold_dir / "dashboard_metrics.parquet"
    dashboard = pd.read_parquet(dashboard_path).drop(
        columns=["predicted_sales_per_sqm", "residual", "model_version"], errors="ignore"
    )
    dashboard = dashboard.merge(champion_rows, on=["store_id", "month_number"], how="left")
    dashboard["model_version"] = model_version
    dashboard.to_parquet(dashboard_path, index=False)
    context = dashboard.copy()
    context["record_type"] = "historical_with_validation_prediction"
    context["limitations"] = (
        "Predictions are out-of-fold estimates; scenario effects are not causal."
    )
    context.to_parquet(settings.gold_dir / "agent_context.parquet", index=False)
    logger.info("training_completed", champion=champion_name, models=len(leaderboard))
    return {
        "champion": champion_name,
        "leaderboard": leaderboard_path,
        "predictions": predictions_path,
        "model": model_path,
        "metadata": metadata_path,
        "importance": importance_path,
        "shap": shap_path,
    }
