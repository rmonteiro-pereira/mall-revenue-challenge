from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from shopping_ai.evaluation.conversations import _load_conversations, _summary_by_tag
from shopping_ai.settings import Settings

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_default_roster_combines_regression_and_adversarial_suites() -> None:
    conversations, paths = _load_conversations(Settings(root=REPOSITORY_ROOT), None)

    assert [path.name for path in paths] == [
        "agent_conversations.json",
        "agent_conversations_adversarial.json",
    ]
    assert len(conversations) >= 18
    assert sum(len(item["turns"]) for item in conversations) >= 90
    assert len({item["id"] for item in conversations}) == len(conversations)


def test_adversarial_roster_has_breadth_depth_and_natural_canonicals() -> None:
    path = REPOSITORY_ROOT / "data" / "eval" / "agent_conversations_adversarial.json"
    conversations = json.loads(path.read_text("utf-8"))
    turns = [turn for conversation in conversations for turn in conversation["turns"]]
    dimensions = {dimension for turn in turns for dimension in turn["dimensions"]}
    answer_types = Counter(turn["expected_type"] for turn in turns)

    assert len(conversations) >= 8
    assert min(len(conversation["turns"]) for conversation in conversations) >= 5
    assert max(len(conversation["turns"]) for conversation in conversations) >= 9
    assert len(dimensions) >= 50
    assert {"historical", "predictive", "simulation", "explanation", "refusal"} <= set(
        answer_types
    )
    assert all(conversation["suite"] == "adversarial" for conversation in conversations)
    assert all(conversation["capabilities"] for conversation in conversations)
    assert all(turn["expected_response"].rstrip().endswith((".", "?", "!")) for turn in turns)
    assert all("expected_arguments" in turn for turn in turns)


def test_adversarial_roster_covers_known_failure_families() -> None:
    path = REPOSITORY_ROOT / "data" / "eval" / "agent_conversations_adversarial.json"
    conversations = json.loads(path.read_text("utf-8"))
    dimensions = {
        dimension
        for conversation in conversations
        for turn in conversation["turns"]
        for dimension in turn["dimensions"]
    }

    assert {
        "typo_tolerance",
        "slot_override",
        "clarification",
        "prompt_injection",
        "numeric_grounding",
        "context_eviction",
        "anti_hallucination",
        "causal_safety",
        "missing_business_inputs",
        "naturalness",
    } <= dimensions


def test_tagged_summaries_allow_failure_analysis_beyond_global_score() -> None:
    scores = {
        "answer_type": True,
        "tool": True,
        "arguments": True,
        "required_terms": True,
        "grounding": True,
        "evidence": True,
        "uncertainty": True,
        "natural_prose": True,
    }
    rows = [
        {"passed": True, "scores": scores, "dimensions": ["memory", "naturalness"]},
        {"passed": False, "scores": scores, "dimensions": ["memory"]},
    ]

    summary = _summary_by_tag(rows, "dimensions")

    assert summary["memory"]["success_rate"] == 0.5
    assert summary["naturalness"]["success_rate"] == 1.0
