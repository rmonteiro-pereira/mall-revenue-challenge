"""HTTP routes delegating to application services."""

from __future__ import annotations

from fastapi import APIRouter, Request

from shopping_ai.agent.contracts import AgentRequest, AgentResponse
from shopping_ai.agent.service import AgentService
from shopping_ai.analytics.service import AnalyticsService
from shopping_ai.api.schemas import SimulationRequest
from shopping_ai.modeling.service import (
    ExplanationResult,
    PredictionRequest,
    PredictionResult,
    PredictionService,
    SimulationResult,
)

router = APIRouter()


def _analytics(request: Request) -> AnalyticsService:
    return request.app.state.analytics


def _predictions(request: Request) -> PredictionService:
    return request.app.state.predictions


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/metadata")
def metadata(request: Request):
    return _analytics(request).metadata()


@router.get("/stores")
def stores(request: Request):
    return _analytics(request).stores()


@router.get("/metrics/history")
def history(request: Request, store_id: str | None = None, month_number: int | None = None):
    return _analytics(request).history(store_id=store_id, month_number=month_number)


@router.get("/analytics/eda-summary")
def eda_summary(request: Request):
    return _analytics(request).eda_summary()


@router.get("/analytics/pca")
def pca(request: Request):
    return _analytics(request).pca()


@router.get("/models/leaderboard")
def leaderboard(request: Request):
    return _analytics(request).leaderboard()


@router.get("/models/validation-predictions")
def validation_predictions(
    request: Request, model: str | None = None, store_id: str | None = None
):
    return _analytics(request).validation_predictions(model=model, store_id=store_id)


@router.post("/predictions", response_model=PredictionResult)
def predict(payload: PredictionRequest, request: Request):
    return _predictions(request).predict(payload)


@router.post("/simulations", response_model=SimulationResult)
def simulate(payload: SimulationRequest, request: Request):
    return _predictions(request).simulate(payload.baseline, payload.scenario)


@router.post("/explanations", response_model=ExplanationResult)
def explain(payload: PredictionRequest, request: Request):
    return _predictions(request).explain(payload)


@router.post("/agent/query", response_model=AgentResponse)
async def agent_query(payload: AgentRequest, request: Request):
    service: AgentService = request.app.state.agent
    return await service.query(payload, request_id=request.state.request_id)
