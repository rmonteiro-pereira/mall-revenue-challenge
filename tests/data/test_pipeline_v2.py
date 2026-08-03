from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from shopping_ai.data.pipeline import build_silver, run_pipeline
from shopping_ai.data.quality import DataQualityError, evaluate_quality
from shopping_ai.settings import Settings

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_pipeline_publishes_medallion_layers(tmp_path: Path) -> None:
    source = REPOSITORY_ROOT / "data" / "raw" / "base_shopping.csv"
    result = run_pipeline(source=source, settings=Settings(root=tmp_path))

    assert result.bronze_file.exists()
    assert result.silver_file.exists()
    assert result.quality_report.exists()
    assert {path.name for path in result.gold_files} == {
        "agent_context.parquet",
        "dashboard_metrics.parquet",
        "model_features.parquet",
    }

    silver = pd.read_parquet(result.silver_file)
    assert len(silver) == 120
    assert silver[["store_id", "month_number"]].duplicated().sum() == 0


def test_quality_gate_identifies_missing_store_month() -> None:
    source = REPOSITORY_ROOT / "data" / "raw" / "base_shopping.csv"
    raw = pd.read_csv(source, sep=";", encoding="utf-8-sig")
    bronze = raw.assign(
        source_file=source.name,
        source_hash="hash",
        ingested_at=pd.Timestamp.utcnow(),
        pipeline_run_id="pipe_test",
        row_number_source=range(2, len(raw) + 2),
    )
    silver = build_silver(bronze).iloc[:-1].copy()
    report = evaluate_quality(silver, pipeline_run_id="pipe_test", dataset_hash="hash")

    assert report.critical_failures
    assert "row_count" in {check.name for check in report.critical_failures}


def test_pipeline_fails_before_silver_on_critical_quality_error(tmp_path: Path) -> None:
    source = REPOSITORY_ROOT / "data" / "raw" / "base_shopping.csv"
    broken = tmp_path / "broken.csv"
    frame = pd.read_csv(source, sep=";", encoding="utf-8-sig").iloc[:-1]
    frame.to_csv(broken, sep=";", index=False, encoding="utf-8")

    settings = Settings(root=tmp_path / "output")
    with pytest.raises(DataQualityError):
        run_pipeline(source=broken, settings=settings)

    assert not (settings.silver_dir / "shopping_clean.parquet").exists()
    assert list(settings.quarantine_dir.glob("failed_*.parquet"))
