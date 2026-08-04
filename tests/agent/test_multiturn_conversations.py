from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from shopping_ai.agent.contracts import AgentRequest
from shopping_ai.agent.guards import validate_numeric_grounding
from shopping_ai.agent.service import AgentService
from shopping_ai.agent.tools import AgentTools
from shopping_ai.analytics.service import AnalyticsService
from shopping_ai.evaluation.scorers import _contains_required
from shopping_ai.modeling.service import PredictionService
from shopping_ai.settings import Settings

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
CONVERSATION_FILES = (
    REPOSITORY_ROOT / "data" / "eval" / "agent_conversations.json",
    REPOSITORY_ROOT / "data" / "demo" / "golden_conversation.json",
)
CONVERSATIONS = [
    conversation
    for path in CONVERSATION_FILES
    for conversation in json.loads(path.read_text("utf-8"))
]


def _matches(actual: dict[str, Any], expected: dict[str, Any]) -> bool:
    for key, value in expected.items():
        if key not in actual:
            return False
        if isinstance(value, dict):
            if not isinstance(actual[key], dict) or not _matches(actual[key], value):
                return False
        elif actual[key] != value:
            return False
    return True


@pytest.mark.parametrize("conversation", CONVERSATIONS, ids=lambda item: item["id"])
def test_multiturn_conversation_retains_context_and_grounding(
    conversation: dict[str, Any],
) -> None:
    settings = Settings(root=REPOSITORY_ROOT)
    service = AgentService(AgentTools(AnalyticsService(settings), PredictionService(settings)))
    history: list[dict[str, str]] = []

    for turn in conversation["turns"]:
        response = asyncio.run(
            service.query(
                AgentRequest(
                    query=turn["query"],
                    context=turn.get("context", {}),
                    history=history[-12:],
                )
            )
        )
        assert response.answer_type == turn["expected_type"], turn["query"]
        selected_tool = response.tool_calls[0].name if response.tool_calls else None
        assert selected_tool == turn["expected_tool"], turn["query"]
        if response.tool_calls:
            call = response.tool_calls[0]
            assert _matches(call.arguments, turn.get("expected_arguments", {}))
            grounded, unsupported = validate_numeric_grounding(
                response.answer,
                {
                    "question": turn["query"],
                    "arguments": call.arguments,
                    "result": call.result,
                },
            )
            assert grounded, unsupported

        if turn.get("requires_evidence"):
            assert response.evidence
        if turn.get("requires_uncertainty"):
            assert response.uncertainty

        assert all(
            _contains_required(response.answer, term) for term in turn["required_terms"]
        )
        assert "req_" not in response.answer
        assert len(response.answer.split()) >= 4
        assert response.answer.rstrip().endswith((".", "?", "!"))

        history.extend(
            [
                {"role": "user", "content": turn["query"]},
                {"role": "assistant", "content": response.answer},
            ]
        )
