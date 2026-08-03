"""Runtime prediction, simulation and explanation facade."""

from __future__ import annotations

import json

import joblib
import pandas as pd
from pydantic import BaseModel, Field

from shopping_ai.analytics.features import build_model_features
from shopping_ai.modeling.registry import FEATURES
from shopping_ai.observability import new_id
from shopping_ai.settings import Settings, load_settings


class PredictionRequest(BaseModel):
    store_id: str
    month_number: int = Field(ge=1, le=12)
    rent_per_sqm: float = Field(gt=0)
    visitor_flow_thousands: float = Field(ge=0)
    event_name: str


class PredictionResult(BaseModel):
    prediction_id: str
    value: float
    prediction_interval: tuple[float, float]
    assumptions: list[str]
    evidence: list[dict]
    model_version: str
    feature_snapshot: dict
    limitations: list[str]
    out_of_distribution: bool


class SimulationResult(BaseModel):
    baseline: PredictionResult
    scenario: PredictionResult
    absolute_difference: float
    percentage_difference: float
    causal_effect: bool = False


class ExplanationResult(BaseModel):
    prediction: PredictionResult
    global_feature_importance: list[dict]
    method: str
    limitations: list[str]


class PredictionService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or load_settings()
        model_dir = self.settings.artifacts_dir / "models"
        self.model = joblib.load(model_dir / "champion_model.joblib")
        self.metadata = json.loads(
            (model_dir / "champion_metadata.json").read_text(encoding="utf-8")
        )
        self.training = pd.read_parquet(self.settings.gold_dir / "model_features.parquet")

    def _features(self, request: PredictionRequest) -> pd.DataFrame:
        base = pd.DataFrame(
            [
                {
                    "month_number": request.month_number,
                    "month_name": "runtime",
                    "store_id": request.store_id,
                    "store_name": request.store_id,
                    "sales_per_sqm": 0.0,
                    "rent_per_sqm": request.rent_per_sqm,
                    "visitor_flow_thousands": request.visitor_flow_thousands,
                    "event_name": request.event_name,
                }
            ]
        )
        return build_model_features(base)

    def predict(self, request: PredictionRequest) -> PredictionResult:
        features = self._features(request)
        value = float(self.model.predict(features[list(FEATURES)])[0])
        residual_low, residual_high = self.metadata["residual_interval_95"]
        flow = self.training["visitor_flow_thousands"]
        rent = self.training["rent_per_sqm"]
        out_of_distribution = bool(
            request.visitor_flow_thousands < flow.min()
            or request.visitor_flow_thousands > flow.max()
            or request.rent_per_sqm < rent.min()
            or request.rent_per_sqm > rent.max()
            or request.store_id not in set(self.training["store_id"])
        )
        snapshot = features.iloc[0][list(FEATURES)].to_dict()
        return PredictionResult(
            prediction_id=new_id("pred"),
            value=value,
            prediction_interval=(value + residual_low, value + residual_high),
            assumptions=[
                "The supplied store, month, rent, flow and event describe the prediction scenario."
            ],
            evidence=[{"type": "model_prediction", "model": self.metadata["model_name"]}],
            model_version=self.metadata["model_version"],
            feature_snapshot=snapshot,
            limitations=self.metadata["limitations"],
            out_of_distribution=out_of_distribution,
        )

    def simulate(
        self, baseline: PredictionRequest, scenario: PredictionRequest
    ) -> SimulationResult:
        base_result = self.predict(baseline)
        scenario_result = self.predict(scenario)
        difference = scenario_result.value - base_result.value
        percentage = 0.0 if base_result.value == 0 else 100 * difference / base_result.value
        return SimulationResult(
            baseline=base_result,
            scenario=scenario_result,
            absolute_difference=difference,
            percentage_difference=percentage,
        )

    def explain(self, request: PredictionRequest) -> ExplanationResult:
        importance_path = self.settings.artifacts_dir / "models" / "feature_importance.csv"
        importance = pd.read_csv(importance_path).to_dict(orient="records")
        return ExplanationResult(
            prediction=self.predict(request),
            global_feature_importance=importance,
            method="Permutation importance on the full published training dataset.",
            limitations=[
                "Global importance does not establish causality.",
                "Correlated features may share or exchange importance.",
            ],
        )
