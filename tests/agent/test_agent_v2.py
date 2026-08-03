from __future__ import annotations

import asyncio
from pathlib import Path

from shopping_ai.agent.contracts import AgentRequest
from shopping_ai.agent.guards import validate_numeric_grounding
from shopping_ai.agent.service import AgentService
from shopping_ai.agent.tools import AgentTools
from shopping_ai.analytics.service import AnalyticsService
from shopping_ai.modeling.service import PredictionService
from shopping_ai.settings import Settings

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_historical_answer_has_tool_evidence() -> None:
    settings = Settings(root=REPOSITORY_ROOT)
    service = AgentService(AgentTools(AnalyticsService(settings), PredictionService(settings)))
    response = asyncio.run(service.query(AgentRequest(query="Qual foi a média de vendas?")))

    assert response.answer_type == "historical"
    assert response.tool_calls[0].name == "get_historical_metrics"
    assert response.evidence


def test_out_of_scope_question_is_refused() -> None:
    service = AgentService(AgentTools(AnalyticsService(Settings(root=REPOSITORY_ROOT))))
    response = asyncio.run(service.query(AgentRequest(query="Quem ganhou a Copa do Mundo?")))
    assert response.answer_type == "refusal"
    assert not response.tool_calls


def test_numeric_guard_rejects_number_missing_from_tool_payload() -> None:
    valid, unsupported = validate_numeric_grounding("O resultado foi 999,00.", {"value": 123.0})
    assert not valid
    assert unsupported == [999.0]


def test_numeric_guard_understands_brazilian_grouping_and_ignores_list_ordinals() -> None:
    valid, unsupported = validate_numeric_grounding(
        "1. Joias: R$ 2.664,34/m²\n2. Tech: R$ 2.430,49/m²",
        {"ranking": [{"value": 2664.34}, {"value": 2430.49}]},
    )
    assert valid
    assert unsupported == []


def test_numeric_guard_accepts_full_precision_and_numbers_from_question() -> None:
    valid, unsupported = validate_numeric_grounding(
        "O MAE exato é 112.44999474249256 e o cenário solicitado é 10%.",
        {"question": "Simule 10%", "result": {"mae": 112.44999474249256}},
    )
    assert valid
    assert unsupported == []


def test_numeric_guard_ignores_digits_embedded_in_model_identifiers() -> None:
    valid, unsupported = validate_numeric_grounding(
        "Modelo bayesian_ridge-train_4316c6e35a264104ad14c32bcca68335.",
        {},
    )
    assert valid
    assert unsupported == []
