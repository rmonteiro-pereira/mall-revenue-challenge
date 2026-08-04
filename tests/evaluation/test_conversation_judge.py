from __future__ import annotations

import pytest

from shopping_ai.evaluation.conversations import _parse_judge_content, resolve_judge_model
from shopping_ai.evaluation.judge_calibration import _matches_expectation


def test_judge_parser_accepts_fenced_json_and_naturalness_score() -> None:
    result = _parse_judge_content(
        """```json
        {
          "semantic_score": 5,
          "contextual_coherence_score": 4,
          "naturalness_score": 4,
          "helpfulness_score": 4,
          "factually_consistent": true,
          "pass": true,
          "reason": "Resposta correta e natural."
        }
        ```"""
    )

    assert result["naturalness_score"] == 4
    assert result["pass"] is True


def test_judge_parser_rejects_scores_outside_rubric() -> None:
    with pytest.raises(ValueError, match="naturalness_score"):
        _parse_judge_content(
            """{
              "semantic_score": 5,
              "contextual_coherence_score": 5,
              "naturalness_score": 6,
              "helpfulness_score": 5,
              "factually_consistent": true,
              "pass": true,
              "reason": "inválida"
            }"""
        )


def test_calibration_checks_boolean_labels_and_score_bands() -> None:
    checks = _matches_expectation(
        {
            "semantic_score": 4,
            "contextual_coherence_score": 5,
            "naturalness_score": 2,
            "helpfulness_score": 3,
            "factually_consistent": True,
            "pass": False,
        },
        {
            "pass": False,
            "factually_consistent": True,
            "semantic_min": 4,
            "naturalness_max": 2,
        },
    )

    assert all(checks.values())


def test_auto_judge_avoids_self_evaluation() -> None:
    assert resolve_judge_model("qwen3.5:9b", "auto") == "qwen3.6:27b"
    assert resolve_judge_model("gpt-oss:20b", "auto") == "qwen3.5:9b"

    with pytest.raises(ValueError, match="independent"):
        resolve_judge_model("qwen3.5:9b", "qwen3.5:9b")
