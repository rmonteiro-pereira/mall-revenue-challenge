from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from shopping_ai.analytics.eda import run_eda
from shopping_ai.analytics.features import build_model_features
from shopping_ai.analytics.pca import run_pca
from shopping_ai.data.pipeline import run_pipeline
from shopping_ai.settings import Settings

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_eda_and_pca_publish_reproducible_artifacts(tmp_path: Path) -> None:
    settings = Settings(root=tmp_path)
    run_pipeline(REPOSITORY_ROOT / "data" / "raw" / "base_shopping.csv", settings)

    eda = run_eda(settings)
    pca = run_pca(settings)

    assert all(path.exists() for path in eda.values())
    assert all(path.exists() for path in pca.values())
    variance = pd.read_csv(pca["variance"])
    config = json.loads(pca["config"].read_text(encoding="utf-8"))
    assert abs(variance["explained_variance_ratio"].sum() - 1) < 1e-10
    assert variance["cumulative_variance_ratio"].is_monotonic_increasing
    assert "sales_per_sqm" not in config["variables"]
    assert {"sales_lag1", "visitor_flow_lag1"}.issubset(config["variables"])
    assert config["standardization"] == "StandardScaler"


def test_lagged_features_are_chronological_within_store() -> None:
    frame = pd.DataFrame(
        {
            "store_id": ["b", "a", "b", "a"],
            "month_number": [2, 2, 1, 1],
            "sales_per_sqm": [220.0, 120.0, 200.0, 100.0],
            "rent_per_sqm": [20.0, 10.0, 20.0, 10.0],
            "visitor_flow_thousands": [2.2, 1.2, 2.0, 1.0],
            "event_name": ["regular"] * 4,
        }
    )

    features = build_model_features(frame)

    assert features.loc[0, "sales_lag1"] == 200.0
    assert features.loc[1, "sales_lag1"] == 100.0
    assert features.loc[0, "visitor_flow_lag1"] == 2.0
    assert features.loc[1, "visitor_flow_lag1"] == 1.0
    assert features.loc[[2, 3], ["sales_lag1", "visitor_flow_lag1"]].isna().all().all()
    assert features["visitor_flow_growth_lag1"].isna().all()
    assert set(features["store_category"]) == {"unknown"}
