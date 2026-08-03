from __future__ import annotations

from pathlib import Path

import pandas as pd

from shopping_ai.data.pipeline import run_pipeline
from shopping_ai.modeling.service import PredictionRequest, PredictionService
from shopping_ai.modeling.training import train_models
from shopping_ai.settings import Settings

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_models_share_month_folds_and_publish_champion(tmp_path: Path) -> None:
    settings = Settings(root=tmp_path)
    run_pipeline(REPOSITORY_ROOT / "data" / "raw" / "base_shopping.csv", settings)
    result = train_models(settings)

    leaderboard = pd.read_csv(result["leaderboard"])
    predictions = pd.read_parquet(result["predictions"])
    assert set(leaderboard["model"]) == {"dummy", "bayesian_ridge", "gam", "catboost"}
    assert all(predictions.groupby("model")["fold"].nunique() == 12)
    assert result["champion"] != "dummy"


def test_prediction_service_returns_version_evidence_and_interval(tmp_path: Path) -> None:
    settings = Settings(root=tmp_path)
    run_pipeline(REPOSITORY_ROOT / "data" / "raw" / "base_shopping.csv", settings)
    # The full candidate matrix is covered above. Reuse the repository model here
    # to exercise only the runtime contract.
    repository_model_dir = REPOSITORY_ROOT / "artifacts" / "models"
    if not (repository_model_dir / "champion_model.joblib").exists():
        train_models(Settings(root=REPOSITORY_ROOT))
    settings_model_dir = settings.artifacts_dir / "models"
    settings_model_dir.mkdir(parents=True, exist_ok=True)
    for name in ("champion_model.joblib", "champion_metadata.json"):
        (settings_model_dir / name).write_bytes((repository_model_dir / name).read_bytes())
    service = PredictionService(settings)
    row = pd.read_parquet(settings.gold_dir / "model_features.parquet").iloc[0]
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
