"""Approved feature and consumer-table builders."""

from __future__ import annotations

import re
import unicodedata

import numpy as np
import pandas as pd

DATA_LIMITATIONS = (
    "Only one annual cycle is available; month and event are perfectly confounded. "
    "Predictions and simulations describe associations, not guaranteed causal effects."
)


def _slug(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", normalized.lower()).strip("_")


def event_group(event: str) -> str:
    value = _slug(event)
    if any(term in value for term in ("black_friday", "desconto", "compras")):
        return "promotional"
    if any(term in value for term in ("natal", "maes", "pais", "namorados", "criancas", "pascoa")):
        return "commemorative"
    if any(term in value for term in ("ferias", "carnaval", "juninas")):
        return "seasonal"
    return "regular"


def build_model_features(silver: pd.DataFrame) -> pd.DataFrame:
    features = silver.copy()
    angle = 2 * np.pi * (features["month_number"] - 1) / 12
    features["month_sin"] = np.sin(angle)
    features["month_cos"] = np.cos(angle)
    features["event_group"] = features["event_name"].map(event_group)
    features["promotional_period"] = (features["event_group"] == "promotional").astype(int)
    features["visitor_flow_promotional"] = (
        features["visitor_flow_thousands"] * features["promotional_period"]
    )
    return features


def build_dashboard_metrics(features: pd.DataFrame) -> pd.DataFrame:
    dashboard = features.copy()
    store_average = dashboard.groupby("store_id", observed=True)["sales_per_sqm"].transform("mean")
    dashboard["sales_vs_store_average"] = dashboard["sales_per_sqm"] - store_average
    dashboard["store_rank"] = (
        dashboard.groupby("month_number", observed=True)["sales_per_sqm"]
        .rank(method="dense", ascending=False)
        .astype(int)
    )
    return dashboard


def build_agent_context(dashboard: pd.DataFrame) -> pd.DataFrame:
    context = dashboard.copy()
    context["record_type"] = "historical"
    context["limitations"] = DATA_LIMITATIONS
    return context
