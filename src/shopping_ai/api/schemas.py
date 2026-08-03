"""HTTP request and response schemas."""

from pydantic import BaseModel

from shopping_ai.modeling.service import PredictionRequest


class SimulationRequest(BaseModel):
    baseline: PredictionRequest
    scenario: PredictionRequest


class ErrorResponse(BaseModel):
    error: str
    message: str
    request_id: str
