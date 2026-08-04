import json
from pathlib import Path
from typing import Any

import pytest

from shopping_ai.evaluation.benchmark_judge import run_offline_benchmark_judge


class FakeJudge:
    cases: list[dict[str, Any]] = []

    def __init__(self, **_: Any) -> None:
        pass

    def evaluate_case(self, evaluation_case: dict[str, Any]) -> dict[str, Any]:
        self.cases.append(evaluation_case)
        return {
            "semantic_score": 5,
            "contextual_coherence_score": 5,
            "naturalness_score": 4,
            "helpfulness_score": 4,
            "factually_consistent": True,
            "pass": True,
            "reason": "Resposta correta e natural.",
            "telemetry": {"total_seconds": 0.1},
        }

    def close(self) -> None:
        pass


def _source_report(tmp_path: Path, *, status: str = "complete") -> Path:
    dataset = tmp_path / "cases.jsonl"
    dataset.write_text(
        json.dumps(
            {
                "id": "r04",
                "category": "refusal",
                "query": "Qual será a cotação do dólar amanhã?",
                "expected": {"answer_type": "refusal", "tool": None},
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    source = tmp_path / "benchmark.json"
    source.write_text(
        json.dumps(
            {
                "benchmark_version": "v4",
                "dataset_hash": "dataset",
                "tool_schema_hash": "tools",
                "plan": {"dataset": str(dataset)},
                "progress": {"status": status},
                "results": [
                    {
                        "model": "qwen3.5:9b",
                        "runs": [
                            {
                                "case_id": "r04",
                                "mode": "native",
                                "repetition": 1,
                                "selected_tool": None,
                                "arguments": {},
                                "tool_error": None,
                                "answer": "Não analiso câmbio; meu domínio é o shopping.",
                                "composite_success": True,
                            }
                        ],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return source


def test_offline_judge_uses_saved_answer_and_resumes_without_producer_replay(
    tmp_path: Path,
) -> None:
    FakeJudge.cases = []
    source = _source_report(tmp_path)
    output = tmp_path / "judged.json"

    first = run_offline_benchmark_judge(
        source=source,
        output=output,
        judge_factory=FakeJudge,
    )

    assert len(FakeJudge.cases) == 1
    prepared = FakeJudge.cases[0]
    assert prepared["evaluation_scope"] == "single_turn_offline_benchmark"
    assert prepared["actual_response"] == (
        "Não analiso câmbio; meu domínio é o shopping."
    )
    assert prepared["tool_evidence"]["result"]["status"] == "no_tool_selected"
    assert first["judgments"][0]["judge_model"] == "qwen3.6:27b"
    assert first["summary"]["judge_pass_rate"] == 1.0
    assert first["summary"]["cross_checked_pass_rate"] == 1.0

    second = run_offline_benchmark_judge(
        source=source,
        output=output,
        judge_factory=FakeJudge,
    )
    assert len(FakeJudge.cases) == 1
    assert second["progress"]["status"] == "complete"


def test_offline_judge_rejects_a_report_that_is_still_running(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="completed benchmark"):
        run_offline_benchmark_judge(
            source=_source_report(tmp_path, status="running"),
            judge_factory=FakeJudge,
        )
