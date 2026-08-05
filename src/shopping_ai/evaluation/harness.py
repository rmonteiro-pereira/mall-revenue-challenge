"""Execute the controlled agent against a versioned evaluation dataset."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from typing import Any

from shopping_ai.agent.contracts import AgentRequest
from shopping_ai.agent.service import AgentService
from shopping_ai.evaluation.scorers import aggregate_scores, score_case
from shopping_ai.evaluation.tracking import log_evaluation
from shopping_ai.settings import Settings, load_settings


def _read_cases(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


async def _run(service: AgentService, cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for case in cases:
        started = perf_counter()
        response = await service.query(
            AgentRequest(query=case["query"], context=case.get("context", {}))
        )
        rows.append(
            {
                "id": case["id"],
                "category": case["category"],
                "response": response.model_dump(mode="json"),
                "scores": score_case(response, case["expected"]),
                "latency_ms": round((perf_counter() - started) * 1000, 3),
            }
        )
    return rows


def run_harness(
    service: AgentService | None = None,
    settings: Settings | None = None,
    cases_path: Path | None = None,
    *,
    track: bool = False,
) -> dict[str, Any]:
    settings = settings or load_settings()
    service = service or AgentService()
    cases_path = cases_path or settings.data_dir / "eval" / "agent_cases.jsonl"
    cases = _read_cases(cases_path)
    rows = asyncio.run(_run(service, cases))
    report: dict[str, Any] = {
        "evaluation_version": "v2",
        "created_at": datetime.now(UTC).isoformat(),
        "dataset_hash": sha256(cases_path.read_bytes()).hexdigest(),
        "cases": len(rows),
        "metrics": aggregate_scores(rows),
        "metrics_by_category": {
            category: aggregate_scores([row for row in rows if row["category"] == category])
            for category in sorted({row["category"] for row in rows})
        },
        "results": rows,
    }
    output = settings.artifacts_dir / "agent_runs"
    output.mkdir(parents=True, exist_ok=True)
    report_path = output / "agent_eval_report.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    report["report_path"] = str(report_path)
    report["mlflow_run_id"] = (
        log_evaluation(
            report["metrics"],
            report_path,
            tracking_uri=f"sqlite:///{(settings.root / 'mlflow.db').resolve().as_posix()}",
        )
        if track
        else None
    )
    return report
