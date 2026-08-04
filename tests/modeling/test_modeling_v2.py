from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from shopping_ai.data.pipeline import run_pipeline
from shopping_ai.modeling.service import PredictionRequest, PredictionService
from shopping_ai.modeling.training import train_models
from shopping_ai.modeling.validation import ValidationResult
from shopping_ai.settings import Settings

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_validation_summary_uses_pooled_errors() -> None:
    predictions = pd.DataFrame(
        {
            "sales_per_sqm": [100.0, 100.0, 110.0],
            "prediction": [100.0, 100.0, 100.0],
            "residual": [0.0, 0.0, 10.0],
            "fold": ["a", "a", "b"],
        }
    )
    folds = pd.DataFrame(
        {"fold": ["a", "b"], "mae": [0.0, 10.0], "rmse": [0.0, 10.0]}
    )
    summary = ValidationResult("test", "rolling_origin", folds, predictions).summary()

    assert summary["rmse"] == pytest.approx((100 / 3) ** 0.5)
    assert summary["mean_fold_rmse"] == pytest.approx(5.0)


def test_models_share_month_folds_and_publish_champion(tmp_path: Path) -> None:
    settings = Settings(root=tmp_path)
    run_pipeline(REPOSITORY_ROOT / "data" / "raw" / "base_shopping.csv", settings)
    result = train_models(settings)

    leaderboard = pd.read_csv(result["leaderboard"])
    predictions = pd.read_parquet(result["predictions"])
    assert set(leaderboard["model"]) == {"dummy", "bayesian_ridge", "gam", "catboost"}
    assert all(predictions.groupby("model")["fold"].nunique() == 6)
    assert set(predictions["fold"].astype(str)) == {"4", "5", "6", "7", "8", "9"}
    assert set(predictions["strategy"]) == {"rolling_origin"}
    assert {"unseen_history_rmse", "cold_start_rmse"} <= set(leaderboard.columns)
    assert leaderboard.iloc[0].rmse <= leaderboard.iloc[-1].rmse
    assert result["champion"] != "dummy"

    metadata = json.loads(Path(result["metadata"]).read_text(encoding="utf-8"))
    challengers = metadata["selection_uncertainty"]["champion_minus_challenger"]
    assert set(challengers) == {"dummy", "bayesian_ridge", "gam", "catboost"} - {
        result["champion"]
    }
    for comparison in challengers.values():
        assert comparison["rmse_diff_ci_low"] <= comparison["rmse_diff_ci_high"]
        assert 0.0 <= comparison["prob_champion_better"] <= 1.0
    assert 0.0 <= metadata["final_holdout"]["residual_band_coverage"] <= 1.0
    assert metadata["conditional_nowcast"]["oof_rmse"] > 0.0


def test_prediction_service_returns_version_evidence_and_interval(tmp_path: Path) -> None:
    settings = Settings(root=tmp_path)
    run_pipeline(REPOSITORY_ROOT / "data" / "raw" / "base_shopping.csv", settings)
    # The full candidate matrix is covered above. Reuse the repository model here
    # to exercise only the runtime contract.
    repository_model_dir = REPOSITORY_ROOT / "artifacts" / "models"
    if not (repository_model_dir / "conditional_nowcast_model.joblib").exists():
        train_models(Settings(root=REPOSITORY_ROOT))
    settings_model_dir = settings.artifacts_dir / "models"
    settings_model_dir.mkdir(parents=True, exist_ok=True)
    for name in (
        "champion_model.joblib",
        "conditional_nowcast_model.joblib",
        "champion_metadata.json",
    ):
        (settings_model_dir / name).write_bytes((repository_model_dir / name).read_bytes())
    service = PredictionService(settings)
    row = pd.read_parquet(settings.gold_dir / "model_features.parquet").iloc[1]
    result = service.predict(
        PredictionRequest(
            store_id=row.store_id,
            month_number=int(row.month_number),
            rent_per_sqm=float(row.rent_per_sqm),
            visitor_flow_thousands=float(row.visitor_flow_thousands),
            event_name=row.event_name,
        )
    )

    assert result.value > 0
    assert result.prediction_interval[0] < result.value < result.prediction_interval[1]
    assert result.model_version
    assert result.evidence
    assert "visitor_flow_thousands" not in result.feature_snapshot
    assert result.feature_snapshot["visitor_flow_lag1"] == row.visitor_flow_lag1
    assert result.feature_snapshot["store_category"] == row.store_category

    baseline = PredictionRequest(
        store_id=row.store_id,
        month_number=int(row.month_number),
        rent_per_sqm=float(row.rent_per_sqm),
        visitor_flow_thousands=float(row.visitor_flow_thousands),
        event_name=row.event_name,
        store_category=row.store_category,
    )
    scenario = baseline.model_copy(
        update={"visitor_flow_thousands": float(row.visitor_flow_thousands) * 1.1}
    )
    simulation = service.simulate(baseline, scenario)
    assert simulation.absolute_difference != 0
    assert simulation.baseline.evidence[0]["type"] == "conditional_nowcast"
    assert simulation.causal_effect is False


def test_one_step_january_forecast_uses_december_history(tmp_path: Path) -> None:
    settings = Settings(root=tmp_path)
    run_pipeline(REPOSITORY_ROOT / "data" / "raw" / "base_shopping.csv", settings)
    repository_model_dir = REPOSITORY_ROOT / "artifacts" / "models"
    if not (repository_model_dir / "conditional_nowcast_model.joblib").exists():
        train_models(Settings(root=REPOSITORY_ROOT))
    settings_model_dir = settings.artifacts_dir / "models"
    settings_model_dir.mkdir(parents=True, exist_ok=True)
    for name in (
        "champion_model.joblib",
        "conditional_nowcast_model.joblib",
        "champion_metadata.json",
    ):
        (settings_model_dir / name).write_bytes((repository_model_dir / name).read_bytes())

    features = pd.read_parquet(settings.gold_dir / "model_features.parquet")
    december = features[features.month_number == 12].iloc[0]
    result = PredictionService(settings).predict(
        PredictionRequest(
            store_id=december.store_id,
            month_number=1,
            forecast_horizon=1,
            rent_per_sqm=float(december.rent_per_sqm),
        )
    )

    assert result.feature_snapshot["sales_lag1"] == december.sales_per_sqm
    assert (
        result.feature_snapshot["visitor_flow_lag1"]
        == december.visitor_flow_thousands
    )
    assert result.feature_snapshot["store_category"] == december.store_category
