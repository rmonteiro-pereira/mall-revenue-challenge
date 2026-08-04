"""Deterministic commands available to the agent."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from shopping_ai.analytics.service import AnalyticsService
from shopping_ai.modeling.service import PredictionRequest, PredictionService


class AgentTools:
    def __init__(
        self,
        analytics: AnalyticsService | None = None,
        predictions: PredictionService | None = None,
    ) -> None:
        self.analytics = analytics or AnalyticsService()
        self.predictions = predictions

    def query_business_metrics(
        self,
        analysis: str = "summary",
        metric: str = "sales_per_sqm",
        store_id: str | None = None,
        month_number: int | None = None,
        comparison_month_number: int | None = None,
        event_name: str | None = None,
        store_category: str | None = None,
        group_by: str | None = None,
    ) -> dict[str, Any]:
        """Query the governed store-month semantic layer without accepting arbitrary SQL."""
        if analysis == "store_ranking" and any(
            value is not None
            for value in (
                store_id,
                month_number,
                comparison_month_number,
                event_name,
                store_category,
                group_by,
            )
        ):
            raise ValueError("Store rankings do not accept store or month filters.")
        if analysis == "period_comparison" and store_id:
            raise ValueError("Per-store period comparisons are not available in this tool.")
        if analysis == "dimension_breakdown" and group_by is None:
            raise ValueError("Dimension breakdown requires group_by.")
        return self.analytics.query_business_metrics(
            analysis=analysis,
            metric=metric,
            store_id=store_id,
            month_number=month_number,
            comparison_month_number=comparison_month_number,
            event_name=event_name,
            store_category=store_category,
            group_by=group_by,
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
            "supported_claims": [
                "Descrever padrões históricos observados por loja e mês.",
                "Quantificar associações entre medidas sem atribuir causalidade.",
                "Relatar desempenho preditivo no protocolo de validação publicado.",
                "Comparar sensibilidades condicionais sob premissas explícitas.",
            ],
            "causal_next_steps": [
                "Definir uma intervenção e uma métrica de resultado antes da análise.",
                "Comparar grupos ou períodos equivalentes e controlar confundidores.",
                "Coletar mais ciclos e, quando viável, usar um experimento randomizado.",
                "Medir custos, margem incremental, conversão e critérios de risco.",
            ],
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
