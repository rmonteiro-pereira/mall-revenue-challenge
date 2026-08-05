"""Executable data-quality gate for the canonical shopping dataset."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
import pandera as pa
from pandera import Check, Column, DataFrameSchema

from shopping_ai.data.contracts import MONTH_NAMES, QualityCheck, QualityReport


class DataQualityError(RuntimeError):
    def __init__(self, report: QualityReport) -> None:
        self.report = report
        names = ", ".join(check.name for check in report.critical_failures)
        super().__init__(f"Data quality gate failed: {names}")


SILVER_SCHEMA = DataFrameSchema(
    {
        "month_number": Column(int, Check.in_range(1, 12), nullable=False),
        "month_name": Column(str, Check.isin(MONTH_NAMES), nullable=False),
        "store_id": Column(str, Check.str_matches(r"^store_[a-z0-9_]+$"), nullable=False),
        "store_name": Column(str, nullable=False),
        "sales_per_sqm": Column(float, Check.greater_than(0), nullable=False, coerce=True),
        "rent_per_sqm": Column(float, Check.greater_than(0), nullable=False, coerce=True),
        "visitor_flow_thousands": Column(
            float, Check.greater_than_or_equal_to(0), nullable=False, coerce=True
        ),
        "event_name": Column(str, nullable=False),
    },
    strict=True,
    coerce=True,
)


def _check(
    name: str,
    passed: bool,
    detail: str = "",
    *,
    severity: Literal["critical", "warning"] = "critical",
) -> QualityCheck:
    return QualityCheck(name=name, severity=severity, passed=bool(passed), detail=detail)


def evaluate_quality(
    frame: pd.DataFrame,
    *,
    pipeline_run_id: str,
    dataset_hash: str,
) -> QualityReport:
    checks: list[QualityCheck] = []
    try:
        SILVER_SCHEMA.validate(frame, lazy=True)
        checks.append(_check("canonical_schema", True))
    except pa.errors.SchemaErrors as exc:
        checks.append(_check("canonical_schema", False, f"{len(exc.failure_cases)} violations"))

    duplicate_count = int(frame.duplicated(["month_number", "store_id"]).sum())
    checks.append(
        _check("unique_store_month", duplicate_count == 0, f"{duplicate_count} duplicates")
    )
    checks.append(_check("row_count", len(frame) == 120, f"observed={len(frame)}, expected=120"))

    by_store = frame.groupby("store_id", observed=True)["month_number"].nunique()
    checks.append(
        _check(
            "twelve_months_per_store",
            len(by_store) == 10 and bool((by_store == 12).all()),
            f"stores={len(by_store)}, coverage={by_store.to_dict()}",
        )
    )
    by_month = frame.groupby("month_number", observed=True)["store_id"].nunique()
    checks.append(
        _check(
            "ten_stores_per_month",
            len(by_month) == 12 and bool((by_month == 10).all()),
            f"months={len(by_month)}, coverage={by_month.to_dict()}",
        )
    )

    for column in ("sales_per_sqm", "rent_per_sqm", "visitor_flow_thousands"):
        values = frame[column].astype(float)
        q1, q3 = values.quantile([0.25, 0.75])
        iqr = q3 - q1
        outliers = int(((values < q1 - 1.5 * iqr) | (values > q3 + 1.5 * iqr)).sum())
        checks.append(
            _check(
                f"iqr_outliers_{column}",
                outliers == 0,
                f"{outliers} observations outside 1.5 IQR",
                severity="warning",
            )
        )
        median = float(values.median())
        mad = float(np.median(np.abs(values - median)))
        robust_outliers = (
            0 if mad == 0 else int((0.6745 * np.abs(values - median) / mad > 3.5).sum())
        )
        checks.append(
            _check(
                f"mad_outliers_{column}",
                robust_outliers == 0,
                f"{robust_outliers} observations with robust z-score > 3.5",
                severity="warning",
            )
        )

    event_pairs = frame[["month_number", "event_name"]].drop_duplicates()
    checks.append(
        _check(
            "month_event_confounding_documented",
            len(event_pairs) == 12 and event_pairs["event_name"].nunique() == 12,
            "Each month maps to exactly one event; effects cannot be separated causally.",
            severity="warning",
        )
    )
    return QualityReport(
        pipeline_run_id=pipeline_run_id,
        dataset_hash=dataset_hash,
        created_at=datetime.now(UTC),
        checks=checks,
    )


def write_quality_report(report: QualityReport, artifact_dir: Path) -> tuple[Path, Path]:
    artifact_dir.mkdir(parents=True, exist_ok=True)
    json_path = artifact_dir / "dq_report.json"
    summary_path = artifact_dir / "dq_summary.md"
    json_path.write_text(
        json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    lines = ["# Data quality summary", "", f"Run: `{report.pipeline_run_id}`", ""]
    for check in report.checks:
        marker = "PASS" if check.passed else "WARN" if check.severity == "warning" else "FAIL"
        detail = f" — {check.detail}" if check.detail else ""
        lines.append(f"- **{marker}** `{check.name}`{detail}")
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, summary_path
