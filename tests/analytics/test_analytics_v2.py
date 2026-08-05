from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from shopping_ai.analytics.eda import run_eda
from shopping_ai.analytics.features import build_model_features
from shopping_ai.analytics.pca import run_pca
from shopping_ai.analytics.service import AnalyticsService
from shopping_ai.data.pipeline import run_pipeline
from shopping_ai.settings import Settings

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SOURCE_FILE = Settings(root=REPOSITORY_ROOT).raw_file


def test_eda_and_pca_publish_reproducible_artifacts(tmp_path: Path) -> None:
    settings = Settings(root=tmp_path)
    run_pipeline(SOURCE_FILE, settings)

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


def test_duckdb_semantic_query_matches_governed_history() -> None:
    service = AnalyticsService(Settings(root=REPOSITORY_ROOT))

    result = service.query_business_metrics(
        analysis="summary",
        metric="sales_per_sqm",
        store_id="store_tech_center",
        month_number=5,
    )
    row = service.history(store_id="store_tech_center", month_number=5)[0]

    assert result["count"] == 1
    assert result["mean"] == row["sales_per_sqm"]
    assert result["evidence"] == [
        {"type": "gold_table", "name": "dashboard_metrics.parquet"}
    ]


def test_semantic_ontology_declares_grain_units_and_unavailable_concepts() -> None:
    service = AnalyticsService(Settings(root=REPOSITORY_ROOT))
    ontology = service.semantic_layer()

    assert ontology["grain"]["keys"] == ["store_id", "month_number"]
    assert ontology["measures"]["sales_per_sqm"]["unit"] == "BRL_per_sqm"
    assert ontology["constraints"]["arbitrary_sql"] is False
    assert "conversion" in ontology["unavailable_concepts"]
    assert ontology["dimensions"]["store"]["resolver"] == "normalized_exact_key_or_label"
    assert ontology["functional_dependencies"][0]["determinant"] == "month_number"


def test_duckdb_semantic_query_groups_registered_entities() -> None:
    service = AnalyticsService(Settings(root=REPOSITORY_ROOT))

    result = service.query_business_metrics(
        analysis="dimension_breakdown",
        metric="sales_per_sqm",
        group_by="category",
    )

    assert result["group_by"] == "category"
    assert result["groups"]
    assert {row["key"] for row in result["groups"]} == {
        row["store_category"] for row in service.history()
    }
    assert "Alimentação" in {row["label"] for row in result["groups"]}
