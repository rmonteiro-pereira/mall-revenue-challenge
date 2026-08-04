"""Runtime prediction, simulation and explanation facade."""

from __future__ import annotations

import json

import joblib
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from shopping_ai.analytics.features import build_model_features
from shopping_ai.modeling.registry import FEATURES, NOWCAST_FEATURES
from shopping_ai.observability import new_id
from shopping_ai.settings import Settings, load_settings


class PredictionRequest(BaseModel):
    store_id: str
    month_number: int = Field(ge=1, le=12)
    rent_per_sqm: float = Field(gt=0)
    visitor_flow_thousands: float | None = Field(default=None, ge=0)
    event_name: str = "Sem evento especial"
    store_category: str | None = None
    sales_lag1: float | None = Field(default=None, gt=0)
    visitor_flow_lag1: float | None = Field(default=None, ge=0)
    visitor_flow_history: list[float] | None = None
    forecast_horizon: int | None = Field(default=None, ge=1, le=1)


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
        self.nowcast_model = joblib.load(model_dir / "conditional_nowcast_model.joblib")
        self.metadata = json.loads(
            (model_dir / "champion_metadata.json").read_text(encoding="utf-8")
        )
        self.training = pd.read_parquet(self.settings.gold_dir / "model_features.parquet")

    def _features(self, request: PredictionRequest) -> pd.DataFrame:
        store_rows = self.training[self.training["store_id"] == request.store_id].sort_values(
            "month_number"
        )
        next_after_latest = (
            not store_rows.empty
            and request.month_number
            == int(store_rows.iloc[-1]["month_number"]) % 12 + 1
        )
        history = (
            store_rows
            if request.forecast_horizon == 1 and next_after_latest
            else store_rows[store_rows["month_number"] < request.month_number]
        )
        previous = history.iloc[-1] if not history.empty else None
        prior_flow = (
            pd.Series(request.visitor_flow_history, dtype=float).tail(3)
            if request.visitor_flow_history is not None
            else history["visitor_flow_thousands"].tail(3).astype(float)
        )
        sales_lag1 = request.sales_lag1
        if sales_lag1 is None and previous is not None:
            sales_lag1 = float(previous["sales_per_sqm"])
        flow_lag1 = request.visitor_flow_lag1
        if flow_lag1 is None and previous is not None:
            flow_lag1 = float(previous["visitor_flow_thousands"])
        elif flow_lag1 is not None:
            if prior_flow.empty:
                prior_flow = pd.Series([flow_lag1], dtype=float)
            else:
                prior_flow.iloc[-1] = flow_lag1
        store_category = request.store_category
        if store_category is None and not store_rows.empty:
            store_category = str(store_rows.iloc[-1]["store_category"])
        base = pd.DataFrame(
            [
                {
                    "month_number": request.month_number,
                    "month_name": "runtime",
                    "store_id": request.store_id,
                    "store_name": "runtime",
                    "sales_per_sqm": 0.0,
                    "rent_per_sqm": request.rent_per_sqm,
                    "visitor_flow_thousands": np.nan,
                    "event_name": request.event_name,
                }
            ]
        )
        runtime = build_model_features(base)
        runtime.loc[0, "sales_lag1"] = sales_lag1
        runtime.loc[0, "visitor_flow_lag1"] = flow_lag1
        runtime.loc[0, "visitor_flow_lag2"] = (
            float(prior_flow.iloc[-2]) if len(prior_flow) >= 2 else np.nan
        )
        runtime.loc[0, "visitor_flow_rolling_3"] = (
            float(prior_flow.mean()) if len(prior_flow) >= 2 else np.nan
        )
        lag2 = runtime.loc[0, "visitor_flow_lag2"]
        runtime.loc[0, "visitor_flow_growth_lag1"] = (
            flow_lag1 / lag2 - 1
            if flow_lag1 is not None and pd.notna(lag2) and lag2 != 0
            else np.nan
        )
        runtime.loc[0, "store_category"] = store_category or "unknown"
        return runtime

    def _conditional_features(self, request: PredictionRequest) -> pd.DataFrame:
        if request.visitor_flow_thousands is None:
            raise ValueError(
                "visitor_flow_thousands is required for a conditional same-month scenario"
            )
        store_rows = self.training[self.training["store_id"] == request.store_id]
        category = request.store_category
        if category is None and not store_rows.empty:
            category = str(store_rows.iloc[-1]["store_category"])
        return pd.DataFrame(
            [{
                "rent_per_sqm": request.rent_per_sqm,
                "visitor_flow_thousands": request.visitor_flow_thousands,
                "store_category": category or "unknown",
            }]
        )

    def predict(self, request: PredictionRequest) -> PredictionResult:
        features = self._features(request)
        value = float(self.model.predict(features[list(FEATURES)])[0])
        residual_low, residual_high = self.metadata["residual_interval_95"]
        flow = self.training["visitor_flow_lag1"].dropna()
        rent = self.training["rent_per_sqm"]
        runtime_flow = features.iloc[0]["visitor_flow_lag1"]
        out_of_distribution = bool(
            (pd.notna(runtime_flow) and (runtime_flow < flow.min() or runtime_flow > flow.max()))
            or request.rent_per_sqm < rent.min()
            or request.rent_per_sqm > rent.max()
            or features.iloc[0]["store_category"]
            not in set(self.training["store_category"])
        )
        snapshot = features.iloc[0][list(FEATURES)].to_dict()
        return PredictionResult(
            prediction_id=new_id("pred"),
            value=value,
            prediction_interval=(value + residual_low, value + residual_high),
            assumptions=[
                "The one-step forecast uses rent, store category and information available "
                "through the preceding month.",
                "Contemporaneous visitor flow is excluded from forecast features.",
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
        base_result = self._predict_conditional(baseline)
        scenario_result = self._predict_conditional(scenario)
        difference = scenario_result.value - base_result.value
        percentage = 0.0 if base_result.value == 0 else 100 * difference / base_result.value
        return SimulationResult(
            baseline=base_result,
            scenario=scenario_result,
            absolute_difference=difference,
            percentage_difference=percentage,
        )

    def _predict_conditional(self, request: PredictionRequest) -> PredictionResult:
        features = self._conditional_features(request)
        value = float(self.nowcast_model.predict(features[list(NOWCAST_FEATURES)])[0])
        metadata = self.metadata["conditional_nowcast"]
        residual_low, residual_high = metadata["residual_interval_95"]
        flow = self.training["visitor_flow_thousands"]
        rent = self.training["rent_per_sqm"]
        category = features.iloc[0]["store_category"]
        out_of_distribution = bool(
            request.visitor_flow_thousands < flow.min()
            or request.visitor_flow_thousands > flow.max()
            or request.rent_per_sqm < rent.min()
            or request.rent_per_sqm > rent.max()
            or category not in set(self.training["store_category"])
        )
        return PredictionResult(
            prediction_id=new_id("sim"),
            value=value,
            prediction_interval=(value + residual_low, value + residual_high),
            assumptions=[
                "This is a conditional same-month scenario using observed or assumed flow.",
                "The difference is associative; it is not an ex-ante forecast or causal effect.",
            ],
            evidence=[{"type": "conditional_nowcast", "model": metadata["model_name"]}],
            model_version=metadata["model_version"],
            feature_snapshot=features.iloc[0][list(NOWCAST_FEATURES)].to_dict(),
            limitations=self.metadata["limitations"],
            out_of_distribution=out_of_distribution,
        )

    def explain(self, request: PredictionRequest) -> ExplanationResult:
        importance_path = self.settings.artifacts_dir / "models" / "feature_importance.csv"
        importance = pd.read_csv(importance_path).to_dict(orient="records")
        return ExplanationResult(
            prediction=self.predict(request),
            global_feature_importance=importance,
            method="Permutation importance aggregated across rolling-origin validation folds.",
            limitations=[
                "Global importance does not establish causality.",
                "Correlated features may share or exchange importance.",
            ],
        )
