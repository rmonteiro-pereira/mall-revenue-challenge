"""Offline LLM-as-judge pass over answers persisted by the heavy benchmark."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from typing import Any

from shopping_ai.agent.guards import unsupported_data_reason
from shopping_ai.agent.tools import AgentTools
from shopping_ai.evaluation.benchmark import _read_cases
from shopping_ai.evaluation.conversations import ConversationJudge, resolve_judge_model
from shopping_ai.settings import Settings, load_settings

JUDGE_REPORT_VERSION = "v1"
_VOLATILE_EVIDENCE_KEYS = {"prediction_id", "explanation_id", "request_id"}


def _write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8")
    temporary.replace(path)


def _stable_evidence(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _stable_evidence(item)
            for key, item in value.items()
            if key not in _VOLATILE_EVIDENCE_KEYS
        }
    if isinstance(value, list):
        return [_stable_evidence(item) for item in value]
    return value


def _tool_evidence(
    run: dict[str, Any], case: dict[str, Any], tools: AgentTools
) -> dict[str, Any]:
    tool_name = run.get("selected_tool")
    arguments = run.get("arguments") or {}
    if run.get("tool_error"):
        result: Any = {"error": run["tool_error"]}
    elif tool_name:
        try:
            result = tools.execute(str(tool_name), arguments)
        except Exception as exc:  # evidence must preserve the benchmark failure mode
            result = {"error": f"{type(exc).__name__}: {exc}"}
    else:
        result = {
            "status": "no_tool_selected",
            "instruction": unsupported_data_reason(case["query"])
            or "Faltam entradas válidas; a resposta não deve inventar dados.",
        }
    return {
        "tool": tool_name,
        "arguments": arguments,
        "result": _stable_evidence(result),
    }


def prepare_offline_judge_case(
    *, run: dict[str, Any], case: dict[str, Any], tools: AgentTools
) -> dict[str, Any]:
    """Build judge input exclusively from persisted output and deterministic evidence."""
    expected = case.get("expected") or {}
    return {
        "evaluation_scope": "single_turn_offline_benchmark",
        "actual_response": str(run.get("answer") or ""),
        "user_message": case["query"],
        "canonical_expected_response": None,
        "golden_expectations": expected,
        "required_semantics": expected.get("required_terms", []),
        "expected_answer_type": expected.get("answer_type", "unknown"),
        "tool_evidence": _tool_evidence(run, case, tools),
        "recent_history_for_context_only": [],
    }


def summarize_judgments(rows: list[dict[str, Any]]) -> dict[str, Any]:
    valid = [row for row in rows if row.get("judgment")]
    errors = [row for row in rows if row.get("error")]
    summary: dict[str, Any] = {
        "judgments": len(valid),
        "errors": len(errors),
        "judge_pass_rate": (
            sum(bool(row["judgment"]["pass"]) for row in valid) / len(valid)
            if valid
            else 0.0
        ),
        "cross_checked_pass_rate": (
            sum(
                bool(row.get("deterministic_composite_success"))
                and bool(row["judgment"]["pass"])
                for row in valid
            )
            / len(valid)
            if valid
            else 0.0
        ),
    }
    for metric in (
        "semantic_score",
        "contextual_coherence_score",
        "naturalness_score",
        "helpfulness_score",
    ):
        summary[f"{metric}_mean"] = (
            sum(float(row["judgment"][metric]) for row in valid) / len(valid)
            if valid
            else 0.0
        )
    return summary


def _group_summaries(rows: list[dict[str, Any]], fields: tuple[str, ...]) -> list[dict[str, Any]]:
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for row in rows:
        key = tuple(row.get(field) for field in fields)
        groups.setdefault(key, []).append(row)
    return [
        {**dict(zip(fields, key, strict=True)), **summarize_judgments(group)}
        for key, group in sorted(groups.items(), key=lambda item: tuple(map(str, item[0])))
    ]


def run_offline_benchmark_judge(
    *,
    source: Path,
    output: Path | None = None,
    judge_model: str = "auto",
    judge_base_url: str = "http://127.0.0.1:11434/v1",
    judge_api_key_env: str | None = None,
    timeout: float = 90.0,
    think: bool = False,
    max_tokens: int | None = None,
    native_ollama: bool = False,
    model: str | None = None,
    mode: str | None = None,
    case_limit: int | None = None,
    settings: Settings | None = None,
    judge_factory: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Judge saved benchmark answers without replaying any producer inference."""
    settings = settings or load_settings()
    source = source if source.is_absolute() else settings.root / source
    benchmark = json.loads(source.read_text("utf-8"))
    if benchmark.get("progress", {}).get("status") != "complete":
        raise ValueError("Offline judging requires a completed benchmark report")
    dataset = Path(benchmark["plan"]["dataset"])
    if not dataset.is_absolute():
        dataset = settings.root / dataset
    cases = {str(case["id"]): case for case in _read_cases(dataset)}
    destination = output or source.with_name(f"{source.stem}-judged.json")
    if not destination.is_absolute():
        destination = settings.root / destination
    source_hash = sha256(source.read_bytes()).hexdigest()
    judge_request = {
        "model": judge_model,
        "base_url": judge_base_url,
        "native_ollama": native_ollama,
        "producer_filter": model,
        "mode_filter": mode,
        "case_limit": case_limit,
    }
    existing: dict[str, Any] | None = None
    if destination.exists():
        candidate = json.loads(destination.read_text("utf-8"))
        if (
            candidate.get("judge_report_version") == JUDGE_REPORT_VERSION
            and candidate.get("source_report_sha256") == source_hash
            and candidate.get("judge_request") == judge_request
        ):
            existing = candidate

    selected: list[tuple[str, dict[str, Any]]] = []
    for bucket in benchmark.get("results", []):
        producer = str(bucket.get("model"))
        if model and producer != model:
            continue
        for run in bucket.get("runs", []):
            if mode and run.get("mode") != mode:
                continue
            selected.append((producer, run))
    if case_limit:
        allowed = list(dict.fromkeys(run["case_id"] for _, run in selected))[:case_limit]
        selected = [(producer, run) for producer, run in selected if run["case_id"] in allowed]

    report: dict[str, Any] = existing or {
        "judge_report_version": JUDGE_REPORT_VERSION,
        "created_at": datetime.now(UTC).isoformat(),
        "source_report": str(source),
        "source_report_sha256": source_hash,
        "source_benchmark_version": benchmark.get("benchmark_version"),
        "source_dataset_hash": benchmark.get("dataset_hash"),
        "source_tool_schema_hash": benchmark.get("tool_schema_hash"),
        "source_plan": benchmark.get("plan"),
        "judge_request": judge_request,
        "judgments": [],
    }
    completed = {
        (row["producer_model"], row["mode"], row["repetition"], row["case_id"])
        for row in report["judgments"]
        if row.get("judgment")
    }
    tools = AgentTools()
    factory = judge_factory or ConversationJudge
    judges: dict[str, Any] = {}
    started = perf_counter()
    total = len(selected)
    try:
        for index, (producer, run) in enumerate(selected, start=1):
            key = (producer, run["mode"], run["repetition"], run["case_id"])
            if key in completed:
                continue
            resolved = resolve_judge_model(producer, judge_model)
            if not resolved:
                raise ValueError("A judge model is required for offline benchmark judging")
            if resolved not in judges:
                api_key = os.getenv(judge_api_key_env, "") if judge_api_key_env else ""
                if judge_api_key_env and not api_key:
                    raise ValueError(f"{judge_api_key_env} is required for the configured judge")
                judges[resolved] = factory(
                    base_url=judge_base_url,
                    model=resolved,
                    api_key=api_key,
                    timeout=timeout,
                    think=think,
                    max_tokens=max_tokens,
                    native_ollama=native_ollama,
                )
            row_started = perf_counter()
            row = {
                "producer_model": producer,
                "mode": run["mode"],
                "repetition": run["repetition"],
                "case_id": run["case_id"],
                "judge_model": resolved,
                "answer_sha256": sha256(str(run.get("answer") or "").encode()).hexdigest(),
                "deterministic_composite_success": bool(run.get("composite_success")),
            }
            try:
                evaluation_case = prepare_offline_judge_case(
                    run=run, case=cases[str(run["case_id"])], tools=tools
                )
                row["judgment"] = judges[resolved].evaluate_case(evaluation_case)
            except Exception as exc:
                row["error"] = f"{type(exc).__name__}: {exc}"
            row["judge_elapsed_seconds"] = round(perf_counter() - row_started, 3)
            report["judgments"] = [
                item
                for item in report["judgments"]
                if (
                    item["producer_model"],
                    item["mode"],
                    item["repetition"],
                    item["case_id"],
                )
                != key
            ]
            report["judgments"].append(row)
            done = sum(bool(item.get("judgment")) for item in report["judgments"])
            errors = sum(bool(item.get("error")) for item in report["judgments"])
            report["progress"] = {
                "status": "running",
                "completed": done,
                "errors": errors,
                "total": total,
                "percent": round(100 * (done + errors) / total, 1) if total else 100.0,
                "producer_model": producer,
                "judge_model": resolved,
                "case_id": run["case_id"],
            }
            _write_report(destination, report)
            print(
                f"[benchmark-judge] {index}/{total} produtor={producer} "
                f"juiz={resolved} caso={run['case_id']} "
                f"status={'erro' if row.get('error') else 'concluido'}",
                file=sys.stderr,
                flush=True,
            )
    finally:
        for judge in judges.values():
            judge.close()

    errors = sum(bool(row.get("error")) for row in report["judgments"])
    report["summary"] = summarize_judgments(report["judgments"])
    report["summary_by_producer_mode"] = _group_summaries(
        report["judgments"], ("producer_model", "mode")
    )
    report["summary_by_judge"] = _group_summaries(report["judgments"], ("judge_model",))
    report["progress"] = {
        "status": "complete" if not errors else "complete_with_errors",
        "completed": len(report["judgments"]) - errors,
        "errors": errors,
        "total": total,
        "percent": 100.0,
        "elapsed_seconds": round(perf_counter() - started, 1),
    }
    report["updated_at"] = datetime.now(UTC).isoformat()
    report["report_path"] = str(destination)
    _write_report(destination, report)
    return report
