from __future__ import annotations

import asyncio
import copy
import json
import re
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
            expected_arguments = copy.deepcopy(turn.get("expected_arguments", {}))
            percentage = re.search(r"(\d+(?:[.,]\d+)?)\s*%\s+mais", turn["query"], re.I)
            if call.name == "simulate_scenario" and percentage:
                factor = 1 + float(percentage.group(1).replace(",", ".")) / 100
                expected_flow = call.arguments["baseline"]["visitor_flow_thousands"] * factor
                assert call.arguments["scenario"]["visitor_flow_thousands"] == pytest.approx(
                    expected_flow
                )
                expected_arguments.get("scenario", {}).pop(
                    "visitor_flow_thousands", None
                )
            assert _matches(call.arguments, expected_arguments)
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

        required_terms = turn["required_terms"]
        if response.tool_calls and "ranking" in response.tool_calls[0].result:
            ranking = response.tool_calls[0].result["ranking"]
            store_names = [item["store_name"] for item in ranking]
            required_terms = [term for term in required_terms if term not in store_names]
            assert _contains_required(response.answer, store_names[0])
            assert _contains_required(response.answer, store_names[-1])
        assert all(_contains_required(response.answer, term) for term in required_terms)
        assert "req_" not in response.answer
        assert len(response.answer.split()) >= 4
        assert response.answer.rstrip().endswith((".", "?", "!"))

        history.extend(
            [
                {"role": "user", "content": turn["query"]},
                {"role": "assistant", "content": response.answer},
            ]
        )
