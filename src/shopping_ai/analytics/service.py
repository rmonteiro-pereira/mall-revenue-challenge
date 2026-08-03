"""Read-only analytics facade shared by API and agent tools."""

from __future__ import annotations

import json
from typing import Any

import pandas as pd

from shopping_ai.settings import Settings, load_settings


class AnalyticsService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or load_settings()

    def _parquet(self, name: str) -> pd.DataFrame:
        path = self.settings.gold_dir / name
        if not path.exists():
            raise FileNotFoundError(f"Required artifact not found: {path}")
        return pd.read_parquet(path)

    def stores(self) -> list[dict[str, str]]:
        frame = self._parquet("dashboard_metrics.parquet")
        return (
            frame[["store_id", "store_name"]]
            .drop_duplicates()
            .sort_values("store_name")
            .to_dict(orient="records")
        )

    def history(
        self,
        *,
        store_id: str | None = None,
        month_number: int | None = None,
    ) -> list[dict[str, Any]]:
        frame = self._parquet("dashboard_metrics.parquet")
        if store_id:
            frame = frame[frame["store_id"] == store_id]
        if month_number:
            frame = frame[frame["month_number"] == month_number]
        return frame.sort_values(["month_number", "store_id"]).to_dict(orient="records")

    def eda_summary(self) -> dict[str, Any]:
        path = self.settings.artifacts_dir / "eda" / "data_profile.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def pca(self) -> dict[str, Any]:
        directory = self.settings.artifacts_dir / "pca"
        return {
            "config": json.loads((directory / "pca_config.json").read_text(encoding="utf-8")),
            "explained_variance": pd.read_csv(directory / "explained_variance.csv").to_dict(
                orient="records"
            ),
            "loadings": pd.read_csv(directory / "loadings.csv").to_dict(orient="records"),
        }

    def leaderboard(self) -> list[dict[str, Any]]:
        path = self.settings.artifacts_dir / "models" / "model_leaderboard.csv"
        return pd.read_csv(path).to_dict(orient="records")

    def validation_predictions(
        self, *, model: str | None = None, store_id: str | None = None
    ) -> list[dict[str, Any]]:
        model_dir = self.settings.artifacts_dir / "models"
        frame = pd.read_parquet(model_dir / "validation_predictions.parquet")
        if model is None:
            metadata = json.loads((model_dir / "champion_metadata.json").read_text("utf-8"))
            model = metadata["model_name"]
        frame = frame[frame["model"] == model]
        if store_id:
            frame = frame[frame["store_id"] == store_id]
        return frame.sort_values(["month_number", "store_id"]).to_dict(orient="records")

    def metadata(self) -> dict[str, Any]:
        model_path = self.settings.artifacts_dir / "models" / "champion_metadata.json"
        model = json.loads(model_path.read_text(encoding="utf-8")) if model_path.exists() else None
        return {
            "dataset": "shopping_performance",
            "target": "sales_per_sqm",
            "grain": "store_month",
            "model": model,
            "limitations": [
                "Store area is unavailable, so total revenue cannot be calculated.",
                "Only one annual cycle is available.",
                "Month and event are perfectly confounded.",
            ],
        }
