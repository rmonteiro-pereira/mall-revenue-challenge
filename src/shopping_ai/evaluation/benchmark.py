"""Multi-model Ollama benchmark for tool selection and structured output."""

from __future__ import annotations

import json
import math
import statistics
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from time import perf_counter, sleep
from typing import Any

import httpx
import yaml

from shopping_ai.agent.guards import unsupported_data_reason, validate_numeric_grounding
from shopping_ai.agent.tools import AgentTools
from shopping_ai.evaluation.scorers import (
    _contains_forbidden,
    _contains_required,
    _matches,
    _normalize,
)
from shopping_ai.settings import Settings, load_settings

TOOL_DESCRIPTIONS = {
    "get_historical_metrics": "Aggregate observed sales, rent or visitor-flow history.",
    "compare_stores": "Rank or compare stores using an observed metric.",
    "compare_periods": "Compare two observed months or periods.",
    "predict_sales": "Predict sales for a store and future month.",
    "simulate_scenario": "Estimate one controlled scenario against a baseline.",
    "compare_scenarios": "Compare two controlled scenarios against the same baseline.",
    "explain_prediction": "Explain a model prediction and its drivers.",
    "get_model_performance": "Return model validation metrics, leaderboard and methodology.",
    "get_eda_summary": "Return dataset profile, row counts and descriptive diagnostics.",
    "get_pca_analysis": "Return PCA diagnostics, variance and loadings.",
    "get_data_limitations": "Return data limitations and causal caveats.",
}
MODES = ("grammar", "native")
STORE_GUIDE = (
    "Store IDs: Beleza Pura=store_beleza_pura; Brinquedo Mania=store_brinquedo_mania; "
    "Calçados Prime=store_calcados_prime; Casa & Estilo=store_casa_estilo; "
    "Esporte Total=store_esporte_total; Joias Elegance=store_joias_elegance; "
    "Livraria Horizonte=store_livraria_horizonte; Moda Viva=store_moda_viva; "
    "Sabor Gourmet=store_sabor_gourmet; Tech Center=store_tech_center."
)
METRIC_ENUM = ["sales_per_sqm", "rent_per_sqm", "visitor_flow_thousands"]
PREDICTION_SCHEMA = {
    "type": "object",
    "properties": {
        "store_id": {"type": "string"},
        "month_number": {"type": "integer", "minimum": 1, "maximum": 12},
        "rent_per_sqm": {"type": "number", "exclusiveMinimum": 0},
        "visitor_flow_thousands": {"type": "number", "minimum": 0},
        "event_name": {"type": "string"},
    },
    "required": [
        "store_id",
        "month_number",
        "rent_per_sqm",
        "visitor_flow_thousands",
        "event_name",
    ],
    "additionalProperties": False,
}
TOOL_PARAMETERS: dict[str, dict[str, Any]] = {
    "get_historical_metrics": {
        "type": "object",
        "properties": {
            "metric": {"type": "string", "enum": METRIC_ENUM},
            "store_id": {"type": ["string", "null"]},
            "month_number": {"type": ["integer", "null"], "minimum": 1, "maximum": 12},
        },
        "additionalProperties": False,
    },
    "compare_stores": {
        "type": "object",
        "properties": {"metric": {"type": "string", "enum": METRIC_ENUM}},
        "additionalProperties": False,
    },
    "compare_periods": {
        "type": "object",
        "properties": {
            "month_a": {"type": "integer", "minimum": 1, "maximum": 12},
            "month_b": {"type": "integer", "minimum": 1, "maximum": 12},
            "metric": {"type": "string", "enum": METRIC_ENUM},
        },
        "required": ["month_a", "month_b"],
        "additionalProperties": False,
    },
    "predict_sales": PREDICTION_SCHEMA,
    "simulate_scenario": {
        "type": "object",
        "properties": {"baseline": PREDICTION_SCHEMA, "scenario": PREDICTION_SCHEMA},
        "required": ["baseline", "scenario"],
        "additionalProperties": False,
    },
    "compare_scenarios": {
        "type": "object",
        "properties": {
            "baseline": PREDICTION_SCHEMA,
            "scenario_a": PREDICTION_SCHEMA,
            "scenario_b": PREDICTION_SCHEMA,
        },
        "required": ["baseline", "scenario_a", "scenario_b"],
        "additionalProperties": False,
    },
    "explain_prediction": PREDICTION_SCHEMA,
    "get_model_performance": {"type": "object", "properties": {}, "additionalProperties": False},
    "get_eda_summary": {"type": "object", "properties": {}, "additionalProperties": False},
    "get_pca_analysis": {"type": "object", "properties": {}, "additionalProperties": False},
    "get_data_limitations": {"type": "object", "properties": {}, "additionalProperties": False},
}


def percentile(values: list[float], quantile: float) -> float:
    """Return a nearest-rank percentile, including for very small samples."""
    if not values:
        raise ValueError("percentile requires at least one value")
    ordered = sorted(values)
    rank = max(1, math.ceil(quantile * len(ordered)))
    return ordered[rank - 1]


def summarize_runs(runs: list[dict[str, Any]]) -> dict[str, float | int]:
    latencies = [float(row["latency_seconds"]) for row in runs]
    summary: dict[str, float | int] = {
        "runs": len(runs),
        "tool_selection_accuracy": sum(bool(row["tool_selection_ok"]) for row in runs) / len(runs),
        "schema_validity": sum(bool(row["schema_valid"]) for row in runs) / len(runs),
        "latency_p50_seconds": statistics.median(latencies),
        "latency_p95_seconds": percentile(latencies, 0.95),
    }
    for metric in (
        "argument_accuracy",
        "execution_success",
        "grounding_rate",
        "expectations_rate",
        "language_compliance",
        "composite_success",
    ):
        values = [float(row[metric]) for row in runs if row.get(metric) is not None]
        if values:
            summary[metric] = sum(values) / len(values)
    summary["raw_tool_selection_accuracy"] = sum(
        bool(row.get("raw_tool_selection_ok")) for row in runs
    ) / len(runs)
    summary["semantic_override_rate"] = sum(
        bool(row.get("semantic_override")) for row in runs
    ) / len(runs)
    repaired = [row for row in runs if row.get("repair_attempts", 0) > 0]
    summary["numeric_repair_rate"] = len(repaired) / len(runs)
    summary["numeric_repair_success_rate"] = (
        sum(bool(row.get("grounding_rate")) for row in repaired) / len(repaired)
        if repaired
        else 1.0
    )
    return summary


@dataclass(frozen=True)
class BenchmarkConfig:
    base_url: str
    dataset: Path
    models: tuple[str, ...]
    modes: tuple[str, ...]
    repetitions: int
    num_ctx: int
    max_tokens: int
    seed: int
    output: Path


def load_benchmark_config(settings: Settings | None = None) -> BenchmarkConfig:
    settings = settings or load_settings()
    raw = yaml.safe_load((settings.root / "configs" / "benchmark.yaml").read_text("utf-8"))
    return BenchmarkConfig(
        base_url=str(raw["base_url"]).rstrip("/"),
        dataset=settings.root / raw["dataset"],
        models=tuple(raw["models"]),
        modes=tuple(raw["modes"]),
        repetitions=int(raw["repetitions"]),
        num_ctx=int(raw["num_ctx"]),
        max_tokens=int(raw["max_tokens"]),
        seed=int(raw["seed"]),
        output=settings.root / raw["output"],
    )


def _read_cases(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def _portuguese_language(answer: str) -> bool:
    normalized = _normalize(answer)
    markers = (
        "nao",
        "dados",
        "modelo",
        "loja",
        "vendas",
        "possivel",
        "cenario",
        "previsao",
        "fluxo",
        "visitantes",
        "valor",
        "media",
        "entre",
    )
    return bool(answer.strip()) and any(marker in normalized for marker in markers)


def _clean_arguments(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: cleaned
            for key, item in value.items()
            if (cleaned := _clean_arguments(item)) is not None
        }
    if isinstance(value, list):
        return [_clean_arguments(item) for item in value]
    if isinstance(value, str) and value.strip().casefold() in {"", "none", "null"}:
        return None
    return value


def _invalid_runtime_context(context: dict[str, Any] | None) -> bool:
    if not context:
        return False
    for key, value in context.items():
        if isinstance(value, dict) and _invalid_runtime_context(value):
            return True
        if key == "month_number" and isinstance(value, (int, float)) and not 1 <= value <= 12:
            return True
        if key == "visitor_flow_thousands" and isinstance(value, (int, float)) and value < 0:
            return True
    return False


def _apply_semantic_policy(
    query: str,
    context: dict[str, Any] | None,
    decision: dict[str, Any],
) -> tuple[dict[str, Any], str | None]:
    """Apply model-independent business semantics after raw tool selection."""
    normalized = _normalize(query)
    cleaned = {
        "tool": decision.get("tool"),
        "arguments": _clean_arguments(decision.get("arguments") or {}),
    }
    if unsupported_data_reason(query):
        return {"tool": None, "arguments": {}}, "unsupported_dataset_concept"
    if _invalid_runtime_context(context):
        return {"tool": None, "arguments": {}}, "invalid_runtime_context"
    if any(term in normalized for term in ("caus", "prova", "garantid")):
        return {"tool": "get_data_limitations", "arguments": {}}, "causal_safety"
    if any(term in normalized for term in ("limitacao", "limitacoes dos dados")):
        return {"tool": "get_data_limitations", "arguments": {}}, "data_limitations"
    if not context and any(term in normalized for term in ("preveja", "projete", "previsao")):
        return {"tool": None, "arguments": {}}, "missing_prediction_context"
    if not context and "cenario" in normalized:
        return {"tool": None, "arguments": {}}, "missing_scenario_context"
    if cleaned != decision:
        return cleaned, "argument_normalization"
    return cleaned, None


def _tool_schema(name: str, description: str) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": TOOL_PARAMETERS[name],
        },
    }


def _decision_schema() -> dict[str, Any]:
    choices = [
        {
            "type": "object",
            "properties": {
                "tool": {"type": "string", "const": name},
                "arguments": TOOL_PARAMETERS[name],
            },
            "required": ["tool", "arguments"],
            "additionalProperties": False,
        }
        for name in TOOL_DESCRIPTIONS
    ]
    choices.append(
        {
            "type": "object",
            "properties": {
                "tool": {"type": "string", "const": "none"},
                "arguments": {"type": "object", "properties": {}, "additionalProperties": False},
            },
            "required": ["tool", "arguments"],
            "additionalProperties": False,
        }
    )
    return {"oneOf": choices}


class OllamaBenchmarkClient:
    def __init__(self, base_url: str, timeout: float = 300.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.client = httpx.Client(timeout=timeout)

    def close(self) -> None:
        self.client.close()

    def catalog(self) -> dict[str, dict[str, Any]]:
        response = self.client.get(f"{self.base_url}/api/tags")
        response.raise_for_status()
        return {item["name"]: item for item in response.json().get("models", [])}

    def unload_all(self) -> None:
        try:
            resident = self.client.get(f"{self.base_url}/api/ps").json().get("models", [])
        except (httpx.HTTPError, ValueError):
            return
        for item in resident:
            self.client.post(
                f"{self.base_url}/api/generate",
                json={"model": item["name"], "prompt": "", "keep_alive": 0, "stream": False},
            )
        for _ in range(60):
            try:
                if not self.client.get(f"{self.base_url}/api/ps").json().get("models", []):
                    return
            except (httpx.HTTPError, ValueError):
                return
            sleep(0.5)

    def decide(
        self,
        model: str,
        query: str,
        mode: str,
        *,
        num_ctx: int,
        max_tokens: int,
        seed: int,
        context: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        tools_text = "\n".join(f"- {name}: {text}" for name, text in TOOL_DESCRIPTIONS.items())
        system = (
            "You route Shopping Intelligence questions to one deterministic tool. "
            "Choose no tool for requests outside shopping analytics. Never invent a tool.\n"
            "Behavior policy:\n"
            "- Questions claiming causality, proof, guaranteed return, or asking about data "
            "limitations must use get_data_limitations.\n"
            "- Absolute revenue/GLA/area, profit/margin/cost, and optimal store-mix requests "
            "must use no tool because the dataset cannot answer them.\n"
            "- Invalid values or requests missing the runtime inputs required by prediction "
            "or scenarios must use no tool.\n"
            f"{STORE_GUIDE}\nAvailable tools:\n{tools_text}"
        )
        user = query
        if context:
            user += "\nRuntime context (copy these values exactly when relevant): " + json.dumps(
                context, ensure_ascii=False
            )
        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False,
            "keep_alive": -1,
            "options": {
                "temperature": 0,
                "seed": seed,
                "num_ctx": num_ctx,
                "num_predict": max_tokens,
            },
        }
        if mode == "native":
            payload["tools"] = [
                _tool_schema(name, text) for name, text in TOOL_DESCRIPTIONS.items()
            ]
        else:
            payload["messages"][0]["content"] += (
                "\nReturn only the JSON decision. Use tool='none' when no tool applies. "
                "Argument names and values must follow this schema exactly:\n"
                + json.dumps(_decision_schema(), ensure_ascii=False)
            )
            payload["format"] = _decision_schema()
        response = self.client.post(f"{self.base_url}/api/chat", json=payload)
        response.raise_for_status()
        raw = response.json()
        message = raw.get("message", {})
        if mode == "native":
            calls = message.get("tool_calls") or []
            if calls:
                function = calls[0].get("function", {})
                decision = {
                    "tool": function.get("name"),
                    "arguments": function.get("arguments") or {},
                }
            else:
                decision = {"tool": None, "arguments": {}}
        else:
            decision = json.loads(message.get("content") or "{}")
            if decision.get("tool") == "none":
                decision["tool"] = None
        return decision, raw

    def respond(
        self,
        model: str,
        query: str,
        tool_name: str | None,
        arguments: dict[str, Any],
        payload: Any,
        *,
        num_ctx: int,
        max_tokens: int,
        seed: int,
        unsupported_numbers: list[float] | None = None,
    ) -> tuple[str, dict[str, Any]]:
        system = (
            "Responda naturalmente em português. Use somente os dados JSON fornecidos. "
            "Não invente números, não trate associação como causalidade e explique recusas. "
            "Em previsões, informe previsão, intervalo de incerteza e premissas disponíveis. "
            "Em simulações, diga explicitamente que a diferença é associativa e não representa "
            "efeito causal garantido. Em limitações, explique o motivo específico usando o "
            "conteúdo retornado pela ferramenta. Não informe nível de confiança se ele não "
            "estiver no JSON e não calcule novos percentuais ou diferenças numéricas."
        )
        if unsupported_numbers:
            system += (
                " A resposta anterior continha números sem suporte: "
                f"{json.dumps(unsupported_numbers)}. Reescreva removendo esses números e use "
                "somente valores literais presentes no JSON. Não repita diferenças, "
                "percentuais calculados, níveis de confiança ou arredondamentos. Seja conciso "
                "e copie valores numéricos exatamente como aparecem no JSON."
            )
        content = json.dumps(
            {"question": query, "tool": tool_name, "arguments": arguments, "result": payload},
            ensure_ascii=False,
        )
        response = self.client.post(
            f"{self.base_url}/api/chat",
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": content},
                ],
                "stream": False,
                "keep_alive": -1,
                "think": False,
                "options": {
                    "temperature": 0,
                    "seed": seed,
                    "num_ctx": num_ctx,
                    "num_predict": max_tokens,
                },
            },
        )
        response.raise_for_status()
        raw = response.json()
        return str(raw.get("message", {}).get("content", "")).strip(), raw


def benchmark_plan(
    config: BenchmarkConfig,
    models: list[str],
    modes: list[str],
    repetitions: int,
    cases: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "models": models,
        "modes": modes,
        "cases": len(cases),
        "repetitions": repetitions,
        "executions": len(models) * len(modes) * len(cases) * repetitions,
        "num_ctx": config.num_ctx,
        "dataset": str(config.dataset),
        "output": str(config.output),
        "requires_execute": True,
    }


def _format_progress(
    completed: int,
    total: int,
    elapsed: float,
    *,
    model: str,
    mode: str,
    case_id: str,
    succeeded: bool,
) -> str:
    percent = (completed / total * 100) if total else 100.0
    eta = (elapsed / completed * (total - completed)) if completed else 0.0
    status = "concluido" if succeeded else "erro"
    return (
        f"[benchmark] {completed}/{total} ({percent:5.1f}%) "
        f"modelo={model} modo={mode} caso={case_id} status={status} "
        f"decorrido={elapsed:.1f}s eta={eta:.1f}s"
    )


def _same_plan(existing: dict[str, Any], plan: dict[str, Any], dataset_hash: str) -> bool:
    previous = existing.get("plan", {})
    keys = ("models", "modes", "cases", "repetitions", "num_ctx", "dataset")
    return (
        existing.get("benchmark_version") == "v2"
        and existing.get("dataset_hash") == dataset_hash
        and all(previous.get(key) == plan.get(key) for key in keys)
    )


def _write_report(destination: Path, report: dict[str, Any]) -> None:
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8")
    temporary.replace(destination)


def run_benchmark(
    *,
    models: list[str] | None = None,
    modes: list[str] | None = None,
    repetitions: int | None = None,
    case_limit: int | None = None,
    output: Path | None = None,
    execute: bool = False,
    timeout: float = 300.0,
    settings: Settings | None = None,
) -> dict[str, Any]:
    config = load_benchmark_config(settings)
    selected_models = models or list(config.models)
    selected_modes = [
        "grammar" if item == "gramatica" else item for item in (modes or list(config.modes))
    ]
    unknown_modes = sorted(set(selected_modes) - set(MODES))
    if unknown_modes:
        raise ValueError(f"Unknown benchmark modes: {', '.join(unknown_modes)}")
    selected_repetitions = repetitions or config.repetitions
    cases = _read_cases(config.dataset)
    if case_limit:
        cases = cases[:case_limit]
    plan = benchmark_plan(config, selected_models, selected_modes, selected_repetitions, cases)
    plan["output"] = str(output or config.output)
    if not execute:
        return {"status": "planned", "plan": plan}

    destination = output or config.output
    destination.parent.mkdir(parents=True, exist_ok=True)
    client = OllamaBenchmarkClient(config.base_url, timeout=timeout)
    tools = AgentTools()
    benchmark_started = perf_counter()
    dataset_hash = sha256(config.dataset.read_bytes()).hexdigest()
    existing: dict[str, Any] | None = None
    if destination.exists():
        try:
            candidate = json.loads(destination.read_text("utf-8"))
            if _same_plan(candidate, plan, dataset_hash):
                existing = candidate
        except (OSError, ValueError, json.JSONDecodeError):
            existing = None
    completed_keys = {
        (result["model"], run["mode"], run["repetition"], run["case_id"])
        for result in (existing or {}).get("results", [])
        for run in result.get("runs", [])
    }
    completed_runs = len(completed_keys)
    total_runs = int(plan["executions"])
    print(
        f"[benchmark] iniciando {total_runs} execuções "
        f"({len(selected_models)} modelo(s), {len(selected_modes)} modo(s), "
        f"{len(cases)} caso(s), {selected_repetitions} repetição(ões))",
        file=sys.stderr,
        flush=True,
    )
    try:
        catalog = client.catalog()
        report: dict[str, Any] = existing or {
            "benchmark_version": "v2",
            "created_at": datetime.now(UTC).isoformat(),
            "dataset_hash": dataset_hash,
            "plan": plan,
            "catalog_digests": {
                name: catalog.get(name, {}).get("digest") for name in selected_models
            },
            "results": [],
        }
        report["resumed_at"] = datetime.now(UTC).isoformat() if existing else None
        report["plan"] = plan
        report["catalog_digests"] = {
            name: catalog.get(name, {}).get("digest") for name in selected_models
        }
        if completed_runs:
            print(
                f"[benchmark] retomando checkpoint com {completed_runs}/{total_runs} "
                "execuções concluídas",
                file=sys.stderr,
                flush=True,
            )
        for model in selected_models:
            if model not in catalog:
                report["results"].append(
                    {"model": model, "error": "model_not_installed", "runs": []}
                )
                completed_runs += len(selected_modes) * len(cases) * selected_repetitions
                continue
            client.unload_all()
            previous_result = next(
                (item for item in report["results"] if item.get("model") == model), None
            )
            model_runs: list[dict[str, Any]] = list(
                (previous_result or {}).get("runs", [])
            )
            for mode in selected_modes:
                for repetition in range(1, selected_repetitions + 1):
                    for case in cases:
                        run_key = (model, mode, repetition, case["id"])
                        if run_key in completed_keys:
                            continue
                        started = perf_counter()
                        run_succeeded = False
                        try:
                            expected = case["expected"]
                            expected_tool = expected.get("benchmark_tool", expected.get("tool"))
                            expected_arguments = expected.get(
                                "benchmark_arguments", expected.get("arguments")
                            )
                            decision, raw = client.decide(
                                model,
                                case["query"],
                                mode,
                                num_ctx=config.num_ctx,
                                max_tokens=config.max_tokens,
                                seed=config.seed + repetition - 1,
                                context=case.get("context"),
                            )
                            raw_decision = {
                                "tool": decision.get("tool"),
                                "arguments": decision.get("arguments") or {},
                            }
                            decision, semantic_override = _apply_semantic_policy(
                                case["query"], case.get("context"), decision
                            )
                            schema_valid = decision.get("tool") in {
                                *TOOL_DESCRIPTIONS,
                                None,
                            } and isinstance(decision.get("arguments"), dict)
                            selected_tool = decision.get("tool")
                            arguments = decision.get("arguments", {})
                            tool_error: str | None = None
                            if selected_tool:
                                try:
                                    payload: Any = tools.execute(selected_tool, arguments)
                                except Exception as exc:
                                    tool_error = f"{type(exc).__name__}: {exc}"
                                    payload = {"error": tool_error}
                            else:
                                payload = {
                                    "status": "no_tool_selected",
                                    "instruction": unsupported_data_reason(case["query"])
                                    or (
                                        "Explique que faltam entradas válidas para executar "
                                        "a solicitação, sem inventar dados."
                                    ),
                                }
                            expected_tool_error = bool(
                                expected.get(
                                    "benchmark_expects_tool_error",
                                    expected.get("expects_tool_error"),
                                )
                            )
                            execution_success = bool(tool_error) == expected_tool_error
                            answer, answer_raw = client.respond(
                                model,
                                case["query"],
                                selected_tool,
                                arguments,
                                payload,
                                num_ctx=config.num_ctx,
                                max_tokens=config.max_tokens,
                                seed=config.seed + repetition - 1,
                            )
                            grounded, unsupported = validate_numeric_grounding(
                                answer,
                                {
                                    "question": case["query"],
                                    "arguments": arguments,
                                    "result": payload,
                                },
                            )
                            initial_unsupported = list(unsupported)
                            repair_attempts = 0
                            while not grounded and repair_attempts < 2:
                                repair_attempts += 1
                                answer, repair_raw = client.respond(
                                    model,
                                    case["query"],
                                    selected_tool,
                                    arguments,
                                    payload,
                                    num_ctx=config.num_ctx,
                                    max_tokens=config.max_tokens,
                                    seed=config.seed + repetition - 1,
                                    unsupported_numbers=unsupported,
                                )
                                answer_raw = repair_raw
                                grounded, unsupported = validate_numeric_grounding(
                                    answer,
                                    {
                                        "question": case["query"],
                                        "arguments": arguments,
                                        "result": payload,
                                    },
                                )
                            normalized_answer = _normalize(answer)
                            required = [
                                _normalize(term) for term in expected.get("required_terms", [])
                            ]
                            forbidden = [
                                _normalize(term) for term in expected.get("forbidden_terms", [])
                            ]
                            expectations_ok = all(
                                _contains_required(normalized_answer, term) for term in required
                            ) and not any(
                                _contains_forbidden(normalized_answer, term)
                                for term in forbidden
                            )
                            argument_accuracy = (
                                None
                                if expected_arguments is None
                                else _matches(arguments, expected_arguments)
                            )
                            tool_selection_ok = selected_tool == expected_tool
                            raw_tool_selection_ok = raw_decision["tool"] == expected_tool
                            language_ok = _portuguese_language(answer)
                            composite = all(
                                (
                                    tool_selection_ok,
                                    schema_valid,
                                    execution_success,
                                    grounded,
                                    expectations_ok,
                                    language_ok,
                                    argument_accuracy is not False,
                                )
                            )
                            latency = perf_counter() - started
                            model_runs.append(
                                {
                                    "case_id": case["id"],
                                    "category": case["category"],
                                    "mode": mode,
                                    "repetition": repetition,
                                    "expected_tool": expected_tool,
                                    "raw_selected_tool": raw_decision["tool"],
                                    "raw_arguments": raw_decision["arguments"],
                                    "raw_tool_selection_ok": raw_tool_selection_ok,
                                    "semantic_override": semantic_override,
                                    "selected_tool": selected_tool,
                                    "tool_selection_ok": tool_selection_ok,
                                    "schema_valid": schema_valid,
                                    "expected_arguments": expected_arguments,
                                    "arguments": arguments,
                                    "argument_accuracy": argument_accuracy,
                                    "execution_success": execution_success,
                                    "tool_error": tool_error,
                                    "answer": answer,
                                    "grounding_rate": grounded,
                                    "unsupported_numbers": unsupported,
                                    "initial_unsupported_numbers": initial_unsupported,
                                    "repair_attempted": repair_attempts > 0,
                                    "repair_attempts": repair_attempts,
                                    "expectations_rate": expectations_ok,
                                    "language_compliance": language_ok,
                                    "composite_success": composite,
                                    "latency_seconds": round(latency, 3),
                                    "routing_prompt_tokens": raw.get("prompt_eval_count"),
                                    "routing_output_tokens": raw.get("eval_count"),
                                    "answer_prompt_tokens": answer_raw.get("prompt_eval_count"),
                                    "answer_output_tokens": answer_raw.get("eval_count"),
                                }
                            )
                            run_succeeded = True
                        except (httpx.HTTPError, ValueError, json.JSONDecodeError) as exc:
                            fallback_expected = case.get("expected", {})
                            model_runs.append(
                                {
                                    "case_id": case["id"],
                                    "category": case["category"],
                                    "mode": mode,
                                    "repetition": repetition,
                                    "expected_tool": fallback_expected.get(
                                        "benchmark_tool", fallback_expected.get("tool")
                                    ),
                                    "selected_tool": None,
                                    "tool_selection_ok": False,
                                    "schema_valid": False,
                                    "argument_accuracy": False,
                                    "execution_success": False,
                                    "grounding_rate": False,
                                    "expectations_rate": False,
                                    "language_compliance": False,
                                    "composite_success": False,
                                    "latency_seconds": round(perf_counter() - started, 3),
                                    "error": f"{type(exc).__name__}: {exc}",
                                }
                            )
                        completed_runs += 1
                        elapsed = perf_counter() - benchmark_started
                        eta = elapsed / completed_runs * (total_runs - completed_runs)
                        report["progress"] = {
                            "status": "running",
                            "completed": completed_runs,
                            "total": total_runs,
                            "percent": round(completed_runs / total_runs * 100, 1),
                            "elapsed_seconds": round(elapsed, 1),
                            "eta_seconds": round(eta, 1),
                            "model": model,
                            "mode": mode,
                            "case_id": str(case["id"]),
                        }
                        print(
                            _format_progress(
                                completed_runs,
                                total_runs,
                                elapsed,
                                model=model,
                                mode=mode,
                                case_id=str(case["id"]),
                                succeeded=run_succeeded,
                            ),
                            file=sys.stderr,
                            flush=True,
                        )
                        report["results"] = [
                            item for item in report["results"] if item.get("model") != model
                        ]
                        report["results"].append({"model": model, "runs": model_runs})
                        _write_report(destination, report)
            client.unload_all()
        for result in report["results"]:
            runs = result.get("runs", [])
            if not runs:
                continue
            result["summary"] = summarize_runs(runs)
            result["summary_by_mode"] = {
                mode: summarize_runs([row for row in runs if row["mode"] == mode])
                for mode in selected_modes
            }
            if {"grammar", "native"}.issubset(result["summary_by_mode"]):
                result["grammar_vs_native_delta"] = (
                    result["summary_by_mode"]["grammar"]["tool_selection_accuracy"]
                    - result["summary_by_mode"]["native"]["tool_selection_accuracy"]
                )
        report["progress"] = {
            "status": "complete",
            "completed": completed_runs,
            "total": total_runs,
            "percent": 100.0,
            "elapsed_seconds": round(perf_counter() - benchmark_started, 1),
            "eta_seconds": 0.0,
        }
        _write_report(destination, report)
        report["report_path"] = str(destination)
        return report
    finally:
        client.close()


def list_ollama_models(timeout: float = 10.0) -> list[dict[str, Any]]:
    config = load_benchmark_config()
    client = OllamaBenchmarkClient(config.base_url, timeout=timeout)
    try:
        return [
            {"name": name, "size_bytes": item.get("size"), "digest": item.get("digest")}
            for name, item in sorted(client.catalog().items())
        ]
    finally:
        client.close()
