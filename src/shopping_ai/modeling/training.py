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

from shopping_ai.modeling.registry import (
    FEATURES,
    NOWCAST_FEATURES,
    PREDICTOR_REGISTRY,
    TARGET,
    build_catboost,
    build_nowcast_bayesian_ridge,
    create_predictor,
)
from shopping_ai.modeling.validation import (
    paired_rmse_fold_bootstrap,
    validate_cold_start,
    validate_rolling_origin,
    validate_temporal,
    validate_unseen_store_with_history,
)
from shopping_ai.observability import get_logger, new_id
from shopping_ai.settings import Settings, load_settings

SIMPLICITY_RANK = {"bayesian_ridge": 1, "gam": 2, "catboost": 3, "dummy": 99}


def _select_champion(leaderboard: pd.DataFrame, tolerance: float = 0.01) -> str:
    candidates = leaderboard[leaderboard["model"] != "dummy"].sort_values("rmse")
    best_rmse = float(candidates.iloc[0]["rmse"])
    comparable = candidates[candidates["rmse"] <= best_rmse * (1 + tolerance)].copy()
    comparable["simplicity"] = comparable["model"].map(SIMPLICITY_RANK)
    return str(comparable.sort_values(["simplicity", "rmse"]).iloc[0]["model"])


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
        validate_rolling_origin(frame, model_name) for model_name in PREDICTOR_REGISTRY
    ]
    leaderboard = pd.DataFrame(result.summary() for result in primary_results).sort_values("rmse")
    unseen_history_results = {
        model_name: validate_unseen_store_with_history(frame, model_name)
        for model_name in PREDICTOR_REGISTRY
    }
    cold_start_results = {
        model_name: validate_cold_start(frame, model_name)
        for model_name in PREDICTOR_REGISTRY
    }
    for prefix, results in (
        ("unseen_history", unseen_history_results),
        ("cold_start", cold_start_results),
    ):
        summary = pd.DataFrame(result.summary() for result in results.values())
        summary = summary.rename(
            columns={
                column: f"{prefix}_{column}"
                for column in summary.columns
                if column not in {"model", "strategy"}
            }
        ).drop(columns="strategy")
        leaderboard = leaderboard.merge(summary, on="model", how="left")
    champion_name = _select_champion(leaderboard)
    champion = create_predictor(champion_name)
    champion.fit(frame[list(FEATURES)], frame[TARGET])
    champion_validation = next(
        result for result in primary_results if result.model_name == champion_name
    )
    residuals = champion_validation.predictions["residual"].to_numpy()
    interval = [float(np.quantile(residuals, 0.025)), float(np.quantile(residuals, 0.975))]
    selection_uncertainty = {
        result.model_name: paired_rmse_fold_bootstrap(champion_validation, result)
        for result in primary_results
        if result.model_name != champion_name
    }

    output = settings.artifacts_dir / "models"
    output.mkdir(parents=True, exist_ok=True)
    leaderboard_path = output / "model_leaderboard.csv"
    predictions_path = output / "validation_predictions.parquet"
    model_path = output / "champion_model.joblib"
    nowcast_model_path = output / "conditional_nowcast_model.joblib"
    metadata_path = output / "champion_metadata.json"
    importance_path = output / "feature_importance.csv"
    shap_path = output / "catboost_shap_summary.csv"
    leaderboard.to_csv(leaderboard_path, index=False)
    all_predictions = pd.concat(
        [result.predictions for result in primary_results], ignore_index=True
    )
    model_version = f"{champion_name}-{run_id}"
    all_predictions["model_version"] = all_predictions["model"].map(
        lambda model_name: f"{model_name}-{run_id}"
    )
    all_predictions.to_parquet(predictions_path, index=False)
    all_predictions.to_parquet(settings.gold_dir / "predictions.parquet", index=False)
    joblib.dump(champion, model_path)
    nowcast = build_nowcast_bayesian_ridge()
    nowcast_residuals = []
    for month in range(4, 13):
        train = frame[frame["month_number"] < month]
        test = frame[frame["month_number"] == month]
        fold_nowcast = build_nowcast_bayesian_ridge()
        fold_nowcast.fit(train[list(NOWCAST_FEATURES)], train[TARGET])
        nowcast_residuals.extend(
            test[TARGET].to_numpy()
            - fold_nowcast.predict(test[list(NOWCAST_FEATURES)])
        )
    nowcast.fit(frame[list(NOWCAST_FEATURES)], frame[TARGET])
    joblib.dump(nowcast, nowcast_model_path)
    nowcast_residual_array = np.asarray(nowcast_residuals, dtype=float)
    temporal = validate_temporal(
        frame, champion_name, residual_interval=(interval[0], interval[1])
    )
    metadata = {
        "model_name": champion_name,
        "model_version": model_version,
        "trained_at": datetime.now(UTC).isoformat(),
        "features": list(FEATURES),
        "target": TARGET,
        "validation": "rolling_origin_months_4_to_9",
        "selection_rule": "Lowest RMSE; prefer simpler model when within 1% of the best.",
        "selection_uncertainty": {
            "method": (
                "Paired fold bootstrap of the pooled-RMSE difference (champion minus "
                "challenger) over the six selection folds; point-estimate ranking is "
                "not statistically separable when the interval crosses zero."
            ),
            "champion_minus_challenger": selection_uncertainty,
        },
        "residual_interval_95": interval,
        "final_holdout": temporal,
        "interval_method": (
            "Heuristic 2.5% and 97.5% quantiles of rolling-origin selection residuals; "
            "not an independently calibrated prediction interval."
        ),
        "conditional_nowcast": {
            "model_name": "bayesian_ridge",
            "model_version": f"conditional-nowcast-{run_id}",
            "features": list(NOWCAST_FEATURES),
            "oof_validation": "rolling_origin_months_4_to_12",
            "oof_mae": float(np.abs(nowcast_residual_array).mean()),
            "oof_rmse": float(np.sqrt(np.mean(nowcast_residual_array**2))),
            "residual_interval_95": [
                float(np.quantile(nowcast_residual_array, 0.025)),
                float(np.quantile(nowcast_residual_array, 0.975)),
            ],
            "purpose": (
                "Conditional same-month scenario using observed or assumed contemporaneous flow; "
                "not an ex-ante forecast and not a causal estimate."
            ),
        },
        "limitations": [
            "One annual cycle does not support robust long-horizon forecasting.",
            "Month and event are perfectly confounded.",
            "Cold-start evidence is limited by ten stores and one singleton category.",
            "The empirical residual band is heuristic and not independently calibrated.",
            "Scenario differences are associative, not guaranteed causal effects.",
        ],
    }
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    fold_importances = []
    for month in range(4, 10):
        train = frame[frame["month_number"] < month]
        test = frame[frame["month_number"] == month]
        fold_model = create_predictor(champion_name)
        fold_model.fit(train[list(FEATURES)], train[TARGET])
        fold_importance = permutation_importance(
            fold_model,
            test[list(FEATURES)],
            test[TARGET],
            n_repeats=20,
            random_state=42 + month,
            scoring="neg_root_mean_squared_error",
        )
        fold_importances.append(fold_importance.importances)
    importance_values = np.concatenate(fold_importances, axis=1)
    importance_frame = pd.DataFrame(
        {
            "feature": FEATURES,
            "importance_mean": importance_values.mean(axis=1),
            "importance_std": importance_values.std(axis=1, ddof=1),
        }
    ).sort_values("importance_mean", ascending=False)
    importance_frame.to_csv(importance_path, index=False)
    importance_frame.to_parquet(settings.gold_dir / "explanations.parquet", index=False)

    # Fábrica concreta (mesma do registro) porque get_feature_importance é específico do CatBoost.
    catboost = build_catboost()
    catboost.fit(frame[list(FEATURES)], frame[TARGET])
    shap_values = catboost.get_feature_importance(
        Pool(
            frame[list(FEATURES)],
            label=frame[TARGET],
            cat_features=["store_category"],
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
        "nowcast_model": nowcast_model_path,
        "metadata": metadata_path,
        "importance": importance_path,
        "shap": shap_path,
    }
