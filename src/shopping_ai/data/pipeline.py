"""Bronze → quality gate → Silver → Gold data pipeline."""

from __future__ import annotations

from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd

from shopping_ai.analytics.features import (
    build_agent_context,
    build_dashboard_metrics,
    build_model_features,
)
from shopping_ai.data.contracts import (
    MONTH_TO_NUMBER,
    RAW_COLUMNS,
    SILVER_COLUMNS,
    PipelineResult,
)
from shopping_ai.data.quality import DataQualityError, evaluate_quality, write_quality_report
from shopping_ai.observability import get_logger, new_id
from shopping_ai.settings import Settings, load_settings


class PipelineError(RuntimeError):
    """Raised when the pipeline cannot publish a valid dataset."""


def _slug(value: str) -> str:
    import re
    import unicodedata

    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", normalized.lower()).strip("_")


def _read_source(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise PipelineError(f"Source file not found: {path}")
    frame = pd.read_csv(path, sep=";", encoding="utf-8-sig")
    missing = sorted(set(RAW_COLUMNS) - set(frame.columns))
    if missing:
        raise PipelineError(f"Source is missing required columns: {missing}")
    return frame[list(RAW_COLUMNS)].copy()


def ingest_bronze(
    source: Path, settings: Settings, run_id: str, dataset_hash: str
) -> tuple[pd.DataFrame, Path]:
    raw = _read_source(source)
    ingested_at = datetime.now(UTC)
    raw["source_file"] = source.name
    raw["source_hash"] = dataset_hash
    raw["ingested_at"] = ingested_at
    raw["pipeline_run_id"] = run_id
    raw["row_number_source"] = np.arange(2, len(raw) + 2, dtype=int)
    settings.bronze_dir.mkdir(parents=True, exist_ok=True)
    output = settings.bronze_dir / "shopping_raw.parquet"
    raw.to_parquet(output, index=False)
    return raw, output


def build_silver(bronze: pd.DataFrame) -> pd.DataFrame:
    frame = bronze.rename(columns=RAW_COLUMNS)
    for column in ("month_name", "store_name", "event_name"):
        frame[column] = frame[column].astype("string").str.strip()
    for column in ("sales_per_sqm", "rent_per_sqm", "visitor_flow_thousands"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce").astype(float)
    frame["month_number"] = frame["month_name"].map(MONTH_TO_NUMBER)
    frame["store_id"] = frame["store_name"].map(lambda value: f"store_{_slug(str(value))}")
    return (
        frame[list(SILVER_COLUMNS)].sort_values(["store_id", "month_number"]).reset_index(drop=True)
    )


def build_gold(silver: pd.DataFrame, settings: Settings) -> list[Path]:
    settings.gold_dir.mkdir(parents=True, exist_ok=True)
    features = build_model_features(silver)
    dashboard = build_dashboard_metrics(features)
    context = build_agent_context(dashboard)

    outputs = {
        "model_features.parquet": features,
        "dashboard_metrics.parquet": dashboard,
        "agent_context.parquet": context,
    }
    paths: list[Path] = []
    for name, frame in outputs.items():
        path = settings.gold_dir / name
        frame.to_parquet(path, index=False)
        paths.append(path)
    return paths


def run_pipeline(source: Path | None = None, settings: Settings | None = None) -> PipelineResult:
    settings = settings or load_settings()
    source = (source or settings.raw_file).resolve()
    dataset_hash = sha256(source.read_bytes()).hexdigest() if source.exists() else "missing"
    run_id = new_id("pipe")
    logger = get_logger("shopping_ai.pipeline").bind(
        pipeline_run_id=run_id, dataset_hash=dataset_hash
    )
    logger.info("pipeline_started", source_file=str(source))
    bronze, bronze_path = ingest_bronze(source, settings, run_id, dataset_hash)
    silver = build_silver(bronze)
    report = evaluate_quality(silver, pipeline_run_id=run_id, dataset_hash=dataset_hash)
    report_path, _ = write_quality_report(report, settings.artifacts_dir / "dq")
    if report.critical_failures:
        settings.quarantine_dir.mkdir(parents=True, exist_ok=True)
        quarantine = settings.quarantine_dir / f"failed_{run_id}.parquet"
        silver.to_parquet(quarantine, index=False)
        logger.error("quality_gate_failed", failures=len(report.critical_failures))
        raise DataQualityError(report)
    settings.silver_dir.mkdir(parents=True, exist_ok=True)
    silver_path = settings.silver_dir / "shopping_clean.parquet"
    silver.to_parquet(silver_path, index=False)
    gold_paths = build_gold(silver, settings)
    logger.info("pipeline_completed", rows=len(silver), warnings=len(report.warnings))
    return PipelineResult(
        pipeline_run_id=run_id,
        dataset_hash=dataset_hash,
        source_file=source,
        bronze_file=bronze_path,
        silver_file=silver_path,
        gold_files=gold_paths,
        quality_report=report_path,
        warnings=len(report.warnings),
    )
