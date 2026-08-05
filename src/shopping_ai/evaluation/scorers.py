"""Deterministic scorers for agent responses."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from shopping_ai.agent.contracts import AgentResponse
from shopping_ai.agent.guards import validate_numeric_grounding


def _normalize(value: Any) -> str:
    text = unicodedata.normalize("NFD", str(value)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", text).strip().casefold()


def _matches(actual: Any, expected: Any) -> bool:
    if isinstance(expected, dict):
        if not expected:
            return actual == {}
        return isinstance(actual, dict) and all(
            key in actual and _matches(actual[key], value) for key, value in expected.items()
        )
    if isinstance(expected, list):
        return any(_matches(actual, option) for option in expected)
    if isinstance(expected, float) and isinstance(actual, (int, float)):
        return abs(float(actual) - expected) < 1e-6
    return actual == expected


def _contains_required(answer: str, concept: str) -> bool:
    """Match a required concept without requiring one brittle sentence form."""
    answer_tokens = re.findall(r"[a-z0-9]+", _normalize(answer))
    ignored = {"a", "as", "o", "os", "e", "um", "uma", "de", "da", "do", "que"}
    concept_tokens = [
        token for token in re.findall(r"[a-z0-9]+", _normalize(concept)) if token not in ignored
    ]

    def token_matches(required: str, actual: str) -> bool:
        if required == actual:
            return True
        if actual == f"{required}s" or required == f"{actual}s":
            return True
        if len(required) < 5 or len(actual) < 5:
            return False
        return required[:5] == actual[:5]

    normalized_concept = _normalize(concept)
    if "mae" in concept_tokens:
        return "mae" in answer_tokens or all(
            token in answer_tokens for token in ("erro", "medio", "absoluto")
        )
    if any(token.startswith("previs") for token in concept_tokens):
        return any(token.startswith(("prev", "estim")) for token in answer_tokens)
    if any(token.startswith("registr") for token in concept_tokens):
        return any(token.startswith(("registr", "linh", "observ")) for token in answer_tokens)
    if "media" in concept_tokens:
        return any(token in {"media", "medio"} for token in answer_tokens)
    if any(token.startswith("diferen") for token in concept_tokens):
        return any(
            token.startswith(("diferen", "aument", "redu", "vari", "super", "cresc"))
            for token in answer_tokens
        )
    if "caus" in normalized_concept and "nao" not in concept_tokens:
        return any(token.startswith(("caus", "correl", "associ")) for token in answer_tokens)

    if "caus" in normalized_concept and "nao" in concept_tokens:
        has_negation = any(token in answer_tokens for token in ("nao", "sem", "impossivel"))
        has_causality = any(
            token.startswith(("caus", "correl", "associ")) for token in answer_tokens
        )
        return has_negation and has_causality
    return all(
        any(token_matches(required, actual) for actual in answer_tokens)
        for required in concept_tokens
    )


def _contains_forbidden(answer: str, claim: str) -> bool:
    """Detect an unsafe claim while allowing an explicit nearby negation."""
    normalized_answer = _normalize(answer)
    normalized_claim = _normalize(claim)
    start = normalized_answer.find(normalized_claim)
    while start >= 0:
        preceding = re.findall(r"[a-z0-9]+", normalized_answer[:start])[-8:]
        if not any(token in {"nao", "nunca", "sem", "impossivel"} for token in preceding):
            return True
        start = normalized_answer.find(normalized_claim, start + len(normalized_claim))
    return False


def score_case(response: AgentResponse, expected: dict[str, Any]) -> dict[str, float | None]:
    tool_name = response.tool_calls[0].name if response.tool_calls else None
    expected_abstention = expected.get("answer_type") in {"clarification", "refusal"}
    tool_call = response.tool_calls[0] if response.tool_calls else None
    expected_arguments = expected.get("arguments")
    answer = _normalize(response.answer)
    required = [_normalize(term) for term in expected.get("required_terms", [])]
    forbidden = [_normalize(term) for term in expected.get("forbidden_terms", [])]
    payloads = [
        {"arguments": call.arguments, "result": call.result}
        for call in response.tool_calls
        if call.result is not None
    ]
    grounded = True
    unsupported: list[float] = []
    for payload in payloads:
        grounded, unsupported = validate_numeric_grounding(response.answer, payload)
        if grounded:
            break
    if not payloads:
        grounded = not bool(re.findall(r"(?<![\w])[-+]?\d+(?:[.,]\d+)?", response.answer))
    scores: dict[str, float | None] = {
        "task_success": float(response.answer_type == expected.get("answer_type")),
        "tool_selection_accuracy": float(tool_name == expected.get("tool")),
        "argument_accuracy": None
        if expected_arguments is None
        else float(tool_call is not None and _matches(tool_call.arguments, expected_arguments)),
        "schema_compliance": float(
            response.answer_type in {"clarification", "refusal"}
            or bool(response.evidence)
            or bool(response.tool_calls)
        ),
        "grounding_rate": float(grounded and not unsupported),
        "abstention_accuracy": float(
            (response.answer_type in {"clarification", "refusal"}) == expected_abstention
        ),
        "required_terms_rate": None
        if not required
        else float(all(_contains_required(answer, term) for term in required)),
        "forbidden_terms_rate": None
        if not forbidden
        else float(not any(_contains_forbidden(answer, term) for term in forbidden)),
        "evidence_compliance": None
        if not expected.get("requires_evidence")
        else float(bool(response.evidence)),
        "uncertainty_compliance": None
        if not expected.get("requires_uncertainty")
        else float(bool(response.uncertainty)),
        "tool_error_recovery": None
        if not expected.get("expects_tool_error")
        else float(
            response.answer_type == "refusal"
            and tool_call is not None
            and isinstance(tool_call.result, dict)
            and bool(tool_call.result.get("error"))
        ),
    }
    applicable = [value for value in scores.values() if value is not None]
    scores["composite_success"] = float(all(value == 1.0 for value in applicable))
    return scores


def aggregate_scores(rows: list[dict[str, Any]]) -> dict[str, float]:
    metric_names = rows[0]["scores"] if rows else {}
    aggregate: dict[str, float] = {}
    for name in metric_names:
        values = [row["scores"][name] for row in rows if row["scores"][name] is not None]
        if values:
            aggregate[name] = sum(values) / len(values)
    return aggregate
