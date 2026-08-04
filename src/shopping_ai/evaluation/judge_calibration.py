"""Calibrate an LLM judge against human-authored adversarial cases."""

from __future__ import annotations

import json
import math
import os
import statistics
import sys
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

from shopping_ai.evaluation.conversations import ConversationJudge
from shopping_ai.settings import Settings, load_settings


def _distribution(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    return {
        "mean": round(statistics.fmean(ordered), 3),
        "p50": round(statistics.median(ordered), 3),
        "p95": round(ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)], 3),
        "maximum": round(ordered[-1], 3),
    }


def _matches_expectation(judgment: dict[str, Any], expected: dict[str, Any]) -> dict[str, bool]:
    checks = {
        "pass": judgment["pass"] is expected["pass"],
        "factually_consistent": judgment["factually_consistent"]
        is expected["factually_consistent"],
    }
    score_names = {
        "semantic": "semantic_score",
        "context": "contextual_coherence_score",
        "naturalness": "naturalness_score",
        "helpfulness": "helpfulness_score",
    }
    for short_name, result_name in score_names.items():
        minimum = expected.get(f"{short_name}_min")
        maximum = expected.get(f"{short_name}_max")
        if minimum is not None:
            checks[f"{short_name}_min"] = judgment[result_name] >= minimum
        if maximum is not None:
            checks[f"{short_name}_max"] = judgment[result_name] <= maximum
    return checks


def run_judge_calibration(
    *,
    model: str,
    base_url: str = "http://127.0.0.1:11434/v1",
    api_key_env: str | None = None,
    dataset: Path | None = None,
    output: Path | None = None,
    timeout: float = 90.0,
    repetitions: int = 1,
    think: bool = False,
    max_tokens: int | None = None,
    native_ollama: bool = False,
    case_id: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or load_settings()
    dataset = dataset or settings.root / "data" / "eval" / "judge_calibration.json"
    output = output or settings.root / "reports" / "judge-calibration-v1.json"
    conversations = json.loads(dataset.read_text("utf-8"))
    api_key = os.getenv(api_key_env, "") if api_key_env else ""
    if api_key_env and not api_key:
        raise ValueError(f"{api_key_env} is required for the configured judge")
    judge = ConversationJudge(
        base_url=base_url,
        model=model,
        api_key=api_key,
        timeout=timeout,
        think=think,
        max_tokens=max_tokens,
        native_ollama=native_ollama,
    )
    rows: list[dict[str, Any]] = []
    started = perf_counter()
    try:
        total = repetitions * sum(
            sum(case_id is None or turn["id"] == case_id for turn in item["turns"])
            for item in conversations
        )
        if total == 0:
            raise ValueError(f"Calibration case not found: {case_id}")
        completed = 0
        for repetition in range(1, repetitions + 1):
            for conversation in conversations:
                history: list[dict[str, str]] = []
                for turn_index, case in enumerate(conversation["turns"], 1):
                    if case_id is not None and case["id"] != case_id:
                        history.extend(
                            [
                                {"role": "user", "content": case["query"]},
                                {"role": "assistant", "content": case["actual_response"]},
                            ]
                        )
                        continue
                    tool = case.get("tool_evidence")
                    body = {
                        "answer": case["actual_response"],
                        "tool_calls": []
                        if tool is None
                        else [
                            {
                                "name": tool["tool"],
                                "arguments": tool.get("arguments", {}),
                                "result": tool.get("result", {}),
                            }
                        ],
                    }
                    turn = {
                        "query": case["query"],
                        "expected_response": case["expected_response"],
                        "required_terms": case.get("required_terms", []),
                        "expected_type": case["answer_type"],
                    }
                    case_started = perf_counter()
                    judgment = judge.evaluate(history=history, turn=turn, body=body)
                    checks = _matches_expectation(judgment, case["expected_judgment"])
                    passed = all(checks.values())
                    completed += 1
                    row = {
                        "conversation_id": conversation["id"],
                        "turn": turn_index,
                        "id": case["id"],
                        "repetition": repetition,
                        "expected": case["expected_judgment"],
                        "judgment": judgment,
                        "checks": checks,
                        "passed": passed,
                        "latency_seconds": round(perf_counter() - case_started, 3),
                    }
                    rows.append(row)
                    print(
                        f"[judge-calibration] {completed}/{total} r{repetition} "
                        f"{conversation['id']}#{turn_index}:{case['id']} "
                        f"{'PASS' if passed else 'FAIL'} "
                        f"({row['latency_seconds']:.1f}s)",
                        file=sys.stderr,
                        flush=True,
                    )
                    history.extend(
                        [
                            {"role": "user", "content": case["query"]},
                            {"role": "assistant", "content": case["actual_response"]},
                        ]
                    )
    finally:
        judge.close()

    verdicts_by_case: dict[str, list[bool]] = {}
    for row in rows:
        verdicts_by_case.setdefault(row["id"], []).append(row["judgment"]["pass"])
    total_latencies = [float(row["latency_seconds"]) for row in rows]
    ttft_values = [
        float(row["judgment"]["telemetry"]["time_to_first_token_seconds"])
        for row in rows
    ]
    throughput_values = [
        float(row["judgment"]["telemetry"]["tokens_per_second"])
        for row in rows
        if row["judgment"]["telemetry"]["tokens_per_second"] is not None
    ]
    retried = sum(row["judgment"]["telemetry"]["attempts"] > 1 for row in rows)
    report = {
        "version": "v1",
        "created_at": datetime.now(UTC).isoformat(),
        "judge": {"model": model, "base_url": base_url},
        "dataset": str(dataset),
        "case_id": case_id,
        "repetitions": repetitions,
        "elapsed_seconds": round(perf_counter() - started, 3),
        "summary": {
            "cases": len(rows),
            "passed": sum(row["passed"] for row in rows),
            "success_rate": sum(row["passed"] for row in rows) / len(rows),
            "verdict_accuracy": sum(row["checks"]["pass"] for row in rows) / len(rows),
            "factuality_accuracy": sum(
                row["checks"]["factually_consistent"] for row in rows
            )
            / len(rows),
            "stable_case_rate": sum(len(set(values)) == 1 for values in verdicts_by_case.values())
            / len(verdicts_by_case),
            "latency_seconds": _distribution(total_latencies),
            "time_to_first_token_seconds": _distribution(ttft_values),
            "tokens_per_second": _distribution(throughput_values),
            "retry_rate": retried / len(rows),
        },
        "rows": rows,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(output)
    report["report_path"] = str(output)
    return report
