"""Reproducible exploratory analysis artifacts."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from shopping_ai.settings import Settings, load_settings

NUMERIC_COLUMNS = ("sales_per_sqm", "rent_per_sqm", "visitor_flow_thousands")


def _descriptive(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for column in NUMERIC_COLUMNS:
        values = frame[column].dropna().astype(float)
        median = values.median()
        mad = np.median(np.abs(values - median))
        row = {
            "variable": column,
            "count": values.count(),
            "mean": values.mean(),
            "median": median,
            "std": values.std(ddof=1),
            "variance": values.var(ddof=1),
            "min": values.min(),
            "q1": values.quantile(0.25),
            "q3": values.quantile(0.75),
            "max": values.max(),
            "iqr": values.quantile(0.75) - values.quantile(0.25),
            "coefficient_of_variation": values.std(ddof=1) / values.mean(),
            "skewness": stats.skew(values, bias=False),
            "kurtosis": stats.kurtosis(values, bias=False),
            "mad": mad,
        }
        rows.append(row)
    return pd.DataFrame(rows)


def _outliers(frame: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict] = []
    for column in NUMERIC_COLUMNS:
        values = frame[column].astype(float)
        q1, q3 = values.quantile([0.25, 0.75])
        iqr = q3 - q1
        median = values.median()
        mad = float(np.median(np.abs(values - median)))
        robust_z = np.zeros(len(values)) if mad == 0 else 0.6745 * (values - median) / mad
        mask = (values < q1 - 1.5 * iqr) | (values > q3 + 1.5 * iqr) | (np.abs(robust_z) > 3.5)
        for index in frame.index[mask]:
            rows.append(
                {
                    "row_index": int(index),
                    "store_id": frame.at[index, "store_id"],
                    "month_number": int(frame.at[index, "month_number"]),
                    "variable": column,
                    "value": float(frame.at[index, column]),
                    "robust_z": float(robust_z[index]),
                }
            )
    return pd.DataFrame(rows)


def run_eda(settings: Settings | None = None) -> dict[str, Path]:
    settings = settings or load_settings()
    source = settings.silver_dir / "shopping_clean.parquet"
    if not source.exists():
        raise FileNotFoundError("Silver data not found. Run `shopping pipeline` first.")
    frame = pd.read_parquet(source)
    output = settings.artifacts_dir / "eda"
    output.mkdir(parents=True, exist_ok=True)

    profile = {
        "rows": len(frame),
        "columns": len(frame.columns),
        "stores": int(frame["store_id"].nunique()),
        "months": int(frame["month_number"].nunique()),
        "events": int(frame["event_name"].nunique()),
        "null_values": int(frame.isna().sum().sum()),
        "duplicate_store_month": int(frame.duplicated(["store_id", "month_number"]).sum()),
        "month_event_perfectly_confounded": bool(
            len(frame[["month_number", "event_name"]].drop_duplicates()) == 12
        ),
    }
    paths = {
        "profile": output / "data_profile.json",
        "descriptive": output / "descriptive_statistics.csv",
        "pearson": output / "correlations_pearson.csv",
        "spearman": output / "correlations_spearman.csv",
        "stores": output / "group_statistics_store.csv",
        "months": output / "group_statistics_month.csv",
        "outliers": output / "outliers.csv",
    }
    paths["profile"].write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
    _descriptive(frame).to_csv(paths["descriptive"], index=False)
    frame[list(NUMERIC_COLUMNS)].corr(method="pearson").to_csv(paths["pearson"])
    frame[list(NUMERIC_COLUMNS)].corr(method="spearman").to_csv(paths["spearman"])
    # pandas-stubs espera list[str | ufunc | Callable]; list é invariante e list[str] não basta.
    aggregations: dict[str, list[Callable[..., Any] | str | np.ufunc]] = {
        column: ["mean", "median", "std"] for column in NUMERIC_COLUMNS
    }
    frame.groupby(["store_id", "store_name"], observed=True).agg(aggregations).to_csv(
        paths["stores"]
    )
    frame.groupby(["month_number", "month_name"], observed=True).agg(aggregations).to_csv(
        paths["months"]
    )
    _outliers(frame).to_csv(paths["outliers"], index=False)
    return paths
