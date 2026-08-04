"""Deterministic commands available to the agent."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from shopping_ai.analytics.service import AnalyticsService
from shopping_ai.modeling.service import PredictionRequest, PredictionService

METRICS = {
    "sales_per_sqm": "sales_per_sqm",
    "rent_per_sqm": "rent_per_sqm",
    "visitor_flow_thousands": "visitor_flow_thousands",
}


class AgentTools:
    def __init__(
        self,
        analytics: AnalyticsService | None = None,
        predictions: PredictionService | None = None,
    ) -> None:
        self.analytics = analytics or AnalyticsService()
        self.predictions = predictions

    def get_historical_metrics(
        self,
        metric: str = "sales_per_sqm",
        store_id: str | None = None,
        month_number: int | None = None,
    ) -> dict[str, Any]:
        if metric not in METRICS:
            raise ValueError(f"Metric is not registered: {metric}")
        rows = self.analytics.history(store_id=store_id, month_number=month_number)
        if not rows:
            raise ValueError("No historical observations match the requested filters.")
        values = np.array([float(row[METRICS[metric]]) for row in rows])
        return {
            "metric": metric,
            "filters": {"store_id": store_id, "month_number": month_number},
            "count": len(values),
            "mean": float(values.mean()),
            "median": float(np.median(values)),
            "minimum": float(values.min()),
            "maximum": float(values.max()),
            "evidence": [{"type": "gold_table", "name": "dashboard_metrics.parquet"}],
        }

    def compare_stores(self, metric: str = "sales_per_sqm") -> dict[str, Any]:
        rows = self.analytics.history()
        grouped: dict[str, list[float]] = {}
        names: dict[str, str] = {}
        for row in rows:
            grouped.setdefault(row["store_id"], []).append(float(row[METRICS[metric]]))
            names[row["store_id"]] = row["store_name"]
        ranking = sorted(
            (
                {"store_id": key, "store_name": names[key], "value": float(np.mean(values))}
                for key, values in grouped.items()
            ),
            key=lambda item: item["value"],
            reverse=True,
        )
        return {
            "metric": metric,
            "ranking": ranking,
            "evidence": [{"type": "gold_table", "name": "dashboard_metrics.parquet"}],
        }

    def compare_periods(
        self, month_a: int, month_b: int, metric: str = "sales_per_sqm"
    ) -> dict[str, Any]:
        first = self.get_historical_metrics(metric=metric, month_number=month_a)
        second = self.get_historical_metrics(metric=metric, month_number=month_b)
        difference = second["mean"] - first["mean"]
        return {
            "metric": metric,
            "month_a": month_a,
            "month_b": month_b,
            "month_a_mean": first["mean"],
            "month_b_mean": second["mean"],
            "absolute_difference": difference,
            "percentage_difference": 0.0
            if first["mean"] == 0
            else 100 * difference / first["mean"],
            "evidence": [{"type": "gold_table", "name": "dashboard_metrics.parquet"}],
        }

    def query_business_metrics(
        self,
        analysis: str = "summary",
        metric: str = "sales_per_sqm",
        store_id: str | None = None,
        month_number: int | None = None,
        comparison_month_number: int | None = None,
    ) -> dict[str, Any]:
        """Query the governed store-month semantic layer without accepting arbitrary SQL."""
        if analysis == "store_ranking" and (
            store_id or month_number or comparison_month_number
        ):
            raise ValueError("Store rankings do not accept store or month filters.")
        if analysis == "period_comparison" and store_id:
            raise ValueError("Per-store period comparisons are not available in this tool.")
        return self.analytics.query_business_metrics(
            analysis=analysis,
            metric=metric,
            store_id=store_id,
            month_number=month_number,
            comparison_month_number=comparison_month_number,
        )

    def predict_sales(self, **arguments: Any) -> dict[str, Any]:
        if self.predictions is None:
            self.predictions = PredictionService(self.analytics.settings)
        return self.predictions.predict(PredictionRequest.model_validate(arguments)).model_dump(
            mode="json"
        )

    def simulate_scenario(
        self, baseline: dict[str, Any], scenario: dict[str, Any]
    ) -> dict[str, Any]:
        if self.predictions is None:
            self.predictions = PredictionService(self.analytics.settings)
        return self.predictions.simulate(
            PredictionRequest.model_validate(baseline), PredictionRequest.model_validate(scenario)
        ).model_dump(mode="json")

    def compare_scenarios(
        self, baseline: dict[str, Any], scenario_a: dict[str, Any], scenario_b: dict[str, Any]
    ) -> dict[str, Any]:
        first = self.simulate_scenario(baseline, scenario_a)
        second = self.simulate_scenario(baseline, scenario_b)
        return {
            "scenario_a": first,
            "scenario_b": second,
            "difference_between_scenarios": (
                second["scenario"]["value"] - first["scenario"]["value"]
            ),
            "causal_effect": False,
        }

    def explain_prediction(self, **arguments: Any) -> dict[str, Any]:
        if self.predictions is None:
            self.predictions = PredictionService(self.analytics.settings)
        return self.predictions.explain(PredictionRequest.model_validate(arguments)).model_dump(
            mode="json"
        )

    def get_model_performance(self) -> dict[str, Any]:
        return {
            "leaderboard": self.analytics.leaderboard(),
            "metadata": self.analytics.metadata()["model"],
            "evidence": [{"type": "artifact", "name": "model_leaderboard.csv"}],
        }

    def get_eda_summary(self) -> dict[str, Any]:
        return {
            **self.analytics.eda_summary(),
            "evidence": [{"type": "artifact", "name": "data_profile.json"}],
        }

    def get_pca_analysis(self) -> dict[str, Any]:
        return {
            **self.analytics.pca(),
            "evidence": [{"type": "artifact", "name": "pca_config.json"}],
        }

    def get_data_limitations(self) -> dict[str, Any]:
        return {
            "limitations": self.analytics.metadata()["limitations"],
            "evidence": [{"type": "metadata", "name": "dataset_limitations"}],
        }

    def registry(self) -> dict[str, Callable[..., dict[str, Any]]]:
        return {
            "query_business_metrics": self.query_business_metrics,
            "predict_sales": self.predict_sales,
            "simulate_scenario": self.simulate_scenario,
            "compare_scenarios": self.compare_scenarios,
            "explain_prediction": self.explain_prediction,
            "get_model_performance": self.get_model_performance,
            "get_eda_summary": self.get_eda_summary,
            "get_pca_analysis": self.get_pca_analysis,
            "get_data_limitations": self.get_data_limitations,
        }

    def execute(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            handler = self.registry()[name]
        except KeyError as exc:
            raise ValueError(f"Tool is not allowed: {name}") from exc
        return handler(**(arguments or {}))
