"""Provider-aware multi-model benchmark for tool selection and structured output."""

from __future__ import annotations

import json
import math
import os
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
from dotenv import load_dotenv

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
    "query_business_metrics": (
        "Query observed sales, rent or visitor-flow metrics using summary, store_ranking "
        "period_comparison or dimension_breakdown analysis. Dimensions are store, month, "
        "event and category."
    ),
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
    "query_business_metrics": {
        "type": "object",
        "properties": {
            "analysis": {
                "type": "string",
                "enum": [
                    "summary",
                    "store_ranking",
                    "period_comparison",
                    "dimension_breakdown",
                ],
            },
            "metric": {"type": "string", "enum": METRIC_ENUM},
            "store_id": {"type": ["string", "null"]},
            "month_number": {"type": ["integer", "null"], "minimum": 1, "maximum": 12},
            "comparison_month_number": {
                "type": ["integer", "null"],
                "minimum": 1,
                "maximum": 12,
            },
            "event_name": {"type": ["string", "null"]},
            "store_category": {"type": ["string", "null"]},
            "group_by": {
                "type": ["string", "null"],
                "enum": ["store", "month", "event", "category", None],
            },
        },
        "required": ["analysis", "metric"],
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
        "end_to_end_total_seconds": sum(latencies),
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
    calls = [call for row in runs for call in row.get("llm_calls", [])]
    summary["llm_calls"] = len(calls)
    summary["llm_request_total_seconds"] = sum(
        float(call.get("request_elapsed_seconds") or 0) for call in calls
    )
    summary["ollama_total_duration_seconds"] = sum(
        float(call.get("ollama_total_duration_seconds") or 0) for call in calls
    )
    summary["load_duration_total_seconds"] = sum(
        float(call.get("load_duration_seconds") or 0) for call in calls
    )
    summary["prompt_eval_duration_total_seconds"] = sum(
        float(call.get("prompt_eval_duration_seconds") or 0) for call in calls
    )
    summary["eval_duration_total_seconds"] = sum(
        float(call.get("eval_duration_seconds") or 0) for call in calls
    )
    summary["output_tokens_total"] = sum(int(call.get("output_tokens") or 0) for call in calls)
    for phase in ("routing", "answer", "repair"):
        phase_calls = [call for call in calls if call.get("phase") == phase]
        ttfts = [float(call["ttft_seconds"]) for call in phase_calls]
        throughputs = [
            float(call["tokens_per_second"])
            for call in phase_calls
            if call.get("tokens_per_second") is not None
        ]
        if ttfts:
            summary[f"{phase}_ttft_p50_seconds"] = statistics.median(ttfts)
            summary[f"{phase}_ttft_p95_seconds"] = percentile(ttfts, 0.95)
        if throughputs:
            summary[f"{phase}_tokens_per_second_p50"] = statistics.median(throughputs)
    eval_tokens = sum(int(call.get("output_tokens") or 0) for call in calls)
    eval_seconds = sum(float(call.get("eval_duration_seconds") or 0) for call in calls)
    if eval_seconds:
        summary["aggregate_tokens_per_second"] = eval_tokens / eval_seconds
    return summary


@dataclass(frozen=True)
class BenchmarkConfig:
    version: str
    provider: str
    base_url: str
    api_key_env: str | None
    app_url: str | None
    app_name: str | None
    dataset: Path
    models: tuple[str, ...]
    modes: tuple[str, ...]
    repetitions: int
    num_ctx: int
    max_tokens: int
    seed: int
    output: Path


def load_benchmark_config(
    settings: Settings | None = None, config_path: Path | None = None
) -> BenchmarkConfig:
    settings = settings or load_settings()
    load_dotenv(settings.root / ".env", override=False)
    source = config_path or settings.root / "configs" / "benchmark.yaml"
    if not source.is_absolute():
        source = settings.root / source
    raw = yaml.safe_load(source.read_text("utf-8"))
    return BenchmarkConfig(
        version=str(raw["version"]),
        provider=str(raw.get("provider", "ollama")).lower(),
        base_url=str(raw["base_url"]).rstrip("/"),
        api_key_env=raw.get("api_key_env"),
        app_url=raw.get("app_url"),
        app_name=raw.get("app_name"),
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
    semantic_layer: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str | None]:
    """Apply model-independent business semantics after raw tool selection."""
    normalized = _normalize(query)
    cleaned = {
        "tool": decision.get("tool"),
        "arguments": _clean_arguments(decision.get("arguments") or {}),
    }
    arguments_cleaned = cleaned != decision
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
    semantic_changed = False
    if cleaned["tool"] == "query_business_metrics":
        arguments = cleaned["arguments"]
        if arguments.get("group_by") and arguments.get("analysis") == "summary":
            arguments["analysis"] = "dimension_breakdown"
            semantic_changed = True
        semantic_layer = semantic_layer or AgentTools().analytics.semantic_layer()
        category = semantic_layer["dimensions"]["category"]
        explicit_breakdown = any(
            term in normalized for term in ("por categoria", "cada categoria", "que categoria")
        )
        if not explicit_breakdown:
            for key, member in category.get("members", {}).items():
                aliases = [key, member["label"], *member.get("aliases", [])]
                if any(_normalize(alias) in normalized for alias in aliases):
                    if arguments.get("store_category") != key:
                        arguments["store_category"] = key
                        semantic_changed = True
                    if arguments.get("group_by") == "category":
                        arguments.pop("group_by")
                        arguments["analysis"] = "summary"
                        semantic_changed = True
                    break
    if semantic_changed:
        return cleaned, "semantic_plan_normalization"
    if arguments_cleaned:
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


def _strip_nulls(value: Any) -> Any:
    """Descarta chaves nulas dos argumentos: o schema estrito do OpenRouter obriga
    campos opcionais a existir como null, e os scorers esperam ausência."""
    if isinstance(value, dict):
        return {key: _strip_nulls(item) for key, item in value.items() if item is not None}
    if isinstance(value, list):
        return [_strip_nulls(item) for item in value]
    return value


def _strict_response_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Reescreve o schema de decisão para validadores estritos de structured output
    (OpenAI/Anthropic): sem oneOf nem const, todo objeto com additionalProperties
    fechado e required completo; opcionais viram nullable e decide() descarta os
    null resultantes."""

    def nullable(prop: Any) -> Any:
        if not isinstance(prop, dict):
            return {"anyOf": [prop, {"type": "null"}]}
        # enum com tipo união é rejeitado pela Anthropic; o ramo anyOf preserva
        # o enum com tipo único e adiciona o null ao lado.
        if "enum" in prop:
            return {"anyOf": [prop, {"type": "null"}]}
        result = dict(prop)
        kind = result.get("type")
        if isinstance(kind, str):
            result["type"] = [kind, "null"]
        elif isinstance(kind, list):
            if "null" not in kind:
                result["type"] = [*kind, "null"]
        elif "anyOf" in result:
            has_null = any(
                isinstance(branch, dict) and branch.get("type") == "null"
                for branch in result["anyOf"]
            )
            if not has_null:
                result["anyOf"] = [*result["anyOf"], {"type": "null"}]
        else:
            return {"anyOf": [prop, {"type": "null"}]}
        return result

    def walk(node: Any) -> Any:
        if isinstance(node, list):
            return [walk(item) for item in node]
        if not isinstance(node, dict):
            return node
        node = {key: walk(value) for key, value in node.items()}
        if "oneOf" in node:
            node["anyOf"] = node.pop("oneOf")
        if "const" in node:
            node["enum"] = [node.pop("const")]
        # A Anthropic rejeita limites numéricos no schema estrito; o prompt textual
        # continua mostrando as faixas e os scorers validam o resultado.
        for bound in ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf"):
            node.pop(bound, None)
        # Enum com tipo união (padrão aceito pelo Ollama em TOOL_PARAMETERS) vira
        # anyOf com enum de tipo único; a Anthropic rejeita a forma combinada.
        kind = node.get("type")
        if isinstance(kind, list) and "null" in kind and isinstance(node.get("enum"), list):
            non_null = [item for item in kind if item != "null"]
            base = dict(node)
            base["type"] = non_null[0] if len(non_null) == 1 else non_null
            base["enum"] = [value for value in base["enum"] if value is not None]
            node = {"anyOf": [base, {"type": "null"}]}
        if node.get("type") == "object" or "properties" in node:
            properties = node.get("properties", {})
            optional = set(properties) - set(node.get("required", []))
            node["properties"] = {
                name: (nullable(prop) if name in optional else prop)
                for name, prop in properties.items()
            }
            node["required"] = list(properties)
            node["additionalProperties"] = False
        return node

    strict = walk(schema)
    if strict.get("type") != "object":
        # A raiz precisa ser um objeto para os validadores estritos; a união dos
        # ramos de ferramenta vai para dentro de "decision" e decide() desembrulha.
        strict = {
            "type": "object",
            "properties": {"decision": strict},
            "required": ["decision"],
            "additionalProperties": False,
        }
    return strict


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

    def _stream_chat(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = dict(payload, stream=True)
        started = perf_counter()
        first_token_at: float | None = None
        content: list[str] = []
        thinking: list[str] = []
        tool_calls: list[dict[str, Any]] = []
        final: dict[str, Any] = {}
        with self.client.stream("POST", f"{self.base_url}/api/chat", json=request) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line.strip():
                    continue
                chunk = json.loads(line)
                message = chunk.get("message") or {}
                chunk_content = str(message.get("content") or "")
                chunk_thinking = str(message.get("thinking") or "")
                chunk_tools = message.get("tool_calls") or []
                if first_token_at is None and (chunk_content or chunk_thinking or chunk_tools):
                    first_token_at = perf_counter()
                content.append(chunk_content)
                thinking.append(chunk_thinking)
                tool_calls.extend(chunk_tools)
                final.update({key: value for key, value in chunk.items() if key != "message"})
        finished = perf_counter()
        final["message"] = {
            "role": "assistant",
            "content": "".join(content),
            "thinking": "".join(thinking),
            "tool_calls": tool_calls,
        }
        final["_telemetry"] = {
            "ttft_seconds": round((first_token_at or finished) - started, 6),
            "request_elapsed_seconds": round(finished - started, 6),
        }
        return final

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
            "stream": True,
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
        raw = self._stream_chat(payload)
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
            if set(decision) == {"decision"}:
                decision = decision.get("decision") or {}
            if decision.get("tool") == "none":
                decision["tool"] = None
            decision["arguments"] = _strip_nulls(decision.get("arguments") or {})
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
        raw = self._stream_chat(
            {
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": content},
                ],
                "stream": True,
                "keep_alive": -1,
                "think": False,
                "options": {
                    "temperature": 0,
                    "seed": seed,
                    "num_ctx": num_ctx,
                    "num_predict": max_tokens,
                },
            }
        )
        return str(raw.get("message", {}).get("content", "")).strip(), raw


class OpenRouterBenchmarkClient(OllamaBenchmarkClient):
    """OpenAI-compatible OpenRouter transport with streaming telemetry."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        app_url: str | None = None,
        app_name: str | None = None,
        timeout: float = 300.0,
    ) -> None:
        if not api_key:
            raise ValueError("OPENROUTER_API_KEY is required to execute this benchmark")
        self.base_url = base_url.rstrip("/")
        headers = {"Authorization": f"Bearer {api_key}"}
        if app_url:
            headers["HTTP-Referer"] = app_url
        if app_name:
            headers["X-OpenRouter-Title"] = app_name
        self.client = httpx.Client(timeout=timeout, headers=headers)

    # Cache do supported_parameters por modelo; atributo de classe para
    # sobreviver a instâncias construídas sem __init__ nos testes.
    _supported: dict[str, frozenset[str]] | None = None

    def catalog(self) -> dict[str, dict[str, Any]]:
        response = self.client.get(f"{self.base_url}/models")
        response.raise_for_status()
        return {item["id"]: item for item in response.json().get("data", [])}

    def unload_all(self) -> None:
        return

    def _supported_for(self, model: str) -> frozenset[str] | None:
        if self._supported is None:
            try:
                catalog = self.catalog()
            except (httpx.HTTPError, ValueError):
                self._supported = {}
            else:
                self._supported = {
                    name: frozenset(item.get("supported_parameters") or [])
                    for name, item in catalog.items()
                }
        entry = self._supported.get(model)
        return entry or None

    @staticmethod
    def _openai_payload(
        payload: dict[str, Any], supported: frozenset[str] | None = None
    ) -> tuple[dict[str, Any], list[str]]:
        request = dict(payload)
        request.pop("keep_alive", None)
        request.pop("think", None)
        options = request.pop("options", {})
        request["temperature"] = options.get("temperature", 0)
        request["seed"] = options.get("seed", 0)
        request["max_tokens"] = options.get("num_predict", 1200)
        request["stream"] = True
        request["stream_options"] = {"include_usage": True}
        request["provider"] = {"require_parameters": True}
        schema = request.pop("format", None)
        if schema is not None:
            request["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "shopping_intelligence_decision",
                    "strict": True,
                    "schema": _strict_response_schema(schema),
                },
            }
        # Com require_parameters, um parâmetro fora do supported_parameters do
        # catálogo derruba o modelo inteiro com 404 (ex.: seed no Opus via Bedrock,
        # temperature nos GPT-5.6). Remover só esses preserva a exigência estrita
        # para o resto e fica registrado na telemetria da execução.
        dropped: list[str] = []
        if supported is not None:
            for param in ("seed", "temperature"):
                if param in request and param not in supported:
                    request.pop(param)
                    dropped.append(param)
        return request, dropped

    # Modelos caros aplicam limite de taxa por rajada; sem backoff, um 429 vira
    # cascata de falhas instantâneas (visto no gpt-5.6-sol). Espera e tenta de novo.
    _RETRY_STATUSES = (429, 500, 502, 503)
    _RETRY_ATTEMPTS = 4

    def _stream_chat(self, payload: dict[str, Any]) -> dict[str, Any]:
        request, dropped = self._openai_payload(
            payload, self._supported_for(str(payload.get("model") or ""))
        )
        attempt = 0
        while True:
            try:
                return self._stream_once(request, dropped)
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status not in self._RETRY_STATUSES or attempt >= self._RETRY_ATTEMPTS:
                    raise
                attempt += 1
                wait = min(120, 15 * 2 ** (attempt - 1))
                print(
                    f"[benchmark] {status} do provider; aguardando {wait}s "
                    f"(tentativa {attempt}/{self._RETRY_ATTEMPTS})",
                    file=sys.stderr,
                    flush=True,
                )
                sleep(wait)

    def _stream_once(self, request: dict[str, Any], dropped: list[str]) -> dict[str, Any]:
        started = perf_counter()
        first_token_at: float | None = None
        content: list[str] = []
        reasoning: list[str] = []
        tool_fragments: dict[int, dict[str, Any]] = {}
        usage: dict[str, Any] = {}
        response_model: str | None = None
        generation_id: str | None = None
        with self.client.stream(
            "POST", f"{self.base_url}/chat/completions", json=request
        ) as response:
            response.raise_for_status()
            generation_id = response.headers.get("X-Generation-Id")
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line.removeprefix("data:").strip()
                if not data or data == "[DONE]":
                    continue
                chunk = json.loads(data)
                response_model = chunk.get("model") or response_model
                usage = chunk.get("usage") or usage
                choice = (chunk.get("choices") or [{}])[0]
                delta = choice.get("delta") or {}
                chunk_content = str(delta.get("content") or "")
                chunk_reasoning = str(
                    delta.get("reasoning") or delta.get("reasoning_content") or ""
                )
                chunk_tools = delta.get("tool_calls") or []
                if first_token_at is None and (
                    chunk_content or chunk_reasoning or chunk_tools
                ):
                    first_token_at = perf_counter()
                content.append(chunk_content)
                reasoning.append(chunk_reasoning)
                for fragment in chunk_tools:
                    index = int(fragment.get("index", 0))
                    target = tool_fragments.setdefault(
                        index,
                        {
                            "id": "",
                            "type": "function",
                            "function": {"name": "", "arguments": ""},
                        },
                    )
                    target["id"] += str(fragment.get("id") or "")
                    function = fragment.get("function") or {}
                    target["function"]["name"] += str(function.get("name") or "")
                    target["function"]["arguments"] += str(
                        function.get("arguments") or ""
                    )
        finished = perf_counter()
        tool_calls = []
        for _, item in sorted(tool_fragments.items()):
            arguments = item["function"]["arguments"] or "{}"
            try:
                item["function"]["arguments"] = json.loads(arguments)
            except json.JSONDecodeError:
                item["function"]["arguments"] = {}
            tool_calls.append(item)
        prompt_tokens = usage.get("prompt_tokens")
        output_tokens = usage.get("completion_tokens")
        generation_seconds = finished - (first_token_at or finished)
        return {
            "model": response_model,
            "generation_id": generation_id,
            "message": {
                "role": "assistant",
                "content": "".join(content),
                "thinking": "".join(reasoning),
                "tool_calls": tool_calls,
            },
            "prompt_eval_count": prompt_tokens,
            "eval_count": output_tokens,
            "usage": usage,
            "_telemetry": {
                "ttft_seconds": round((first_token_at or finished) - started, 6),
                "request_elapsed_seconds": round(finished - started, 6),
                "generation_elapsed_seconds": round(generation_seconds, 6),
                "dropped_parameters": dropped,
            },
        }


def _call_telemetry(raw: dict[str, Any], *, phase: str, attempt: int = 0) -> dict[str, Any]:
    def seconds(field: str) -> float | None:
        value = raw.get(field)
        return round(float(value) / 1_000_000_000, 6) if value is not None else None

    eval_seconds = seconds("eval_duration") or raw.get("_telemetry", {}).get(
        "generation_elapsed_seconds"
    )
    output_tokens = raw.get("eval_count")
    return {
        "phase": phase,
        "attempt": attempt,
        "ttft_seconds": raw.get("_telemetry", {}).get("ttft_seconds"),
        "request_elapsed_seconds": raw.get("_telemetry", {}).get(
            "request_elapsed_seconds"
        ),
        "generation_elapsed_seconds": raw.get("_telemetry", {}).get(
            "generation_elapsed_seconds"
        ),
        "ollama_total_duration_seconds": seconds("total_duration"),
        "load_duration_seconds": seconds("load_duration"),
        "prompt_eval_duration_seconds": seconds("prompt_eval_duration"),
        "eval_duration_seconds": eval_seconds,
        "prompt_tokens": raw.get("prompt_eval_count"),
        "output_tokens": output_tokens,
        "tokens_per_second": (
            round(float(output_tokens) / eval_seconds, 3)
            if output_tokens is not None and eval_seconds
            else None
        ),
        "dropped_parameters": raw.get("_telemetry", {}).get("dropped_parameters", []),
    }


def benchmark_plan(
    config: BenchmarkConfig,
    models: list[str],
    modes: list[str],
    repetitions: int,
    cases: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "version": config.version,
        "models": models,
        "provider": config.provider,
        "modes": modes,
        "cases": len(cases),
        "repetitions": repetitions,
        "executions": len(models) * len(modes) * len(cases) * repetitions,
        "num_ctx": config.num_ctx,
        "max_tokens": config.max_tokens,
        "seed": config.seed,
        "dataset": str(config.dataset),
        "output": str(config.output),
        "requires_execute": True,
        "telemetry": "streaming_ttft_tokens_per_second_and_total_time",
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


def _same_plan(
    existing: dict[str, Any],
    plan: dict[str, Any],
    dataset_hash: str,
    tool_schema_hash: str,
) -> bool:
    previous = existing.get("plan", {})
    keys = (
        "models",
        "provider",
        "modes",
        "cases",
        "repetitions",
        "num_ctx",
        "max_tokens",
        "seed",
        "dataset",
        "telemetry",
    )
    return (
        existing.get("benchmark_version") == plan["version"]
        and existing.get("dataset_hash") == dataset_hash
        and existing.get("tool_schema_hash") == tool_schema_hash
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
    config_path: Path | None = None,
) -> dict[str, Any]:
    config = load_benchmark_config(settings, config_path)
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
    if config.provider == "ollama":
        client: OllamaBenchmarkClient = OllamaBenchmarkClient(
            config.base_url, timeout=timeout
        )
    elif config.provider == "openrouter":
        key_name = config.api_key_env or "OPENROUTER_API_KEY"
        client = OpenRouterBenchmarkClient(
            config.base_url,
            os.getenv(key_name, ""),
            app_url=os.getenv("OPENROUTER_SITE_URL", config.app_url or "") or None,
            app_name=os.getenv("OPENROUTER_APP_NAME", config.app_name or "") or None,
            timeout=timeout,
        )
    else:
        raise ValueError(f"Unsupported benchmark provider: {config.provider}")
    tools = AgentTools()
    benchmark_started = perf_counter()
    dataset_hash = sha256(config.dataset.read_bytes()).hexdigest()
    tool_schema_hash = sha256(
        json.dumps(
            {"descriptions": TOOL_DESCRIPTIONS, "parameters": TOOL_PARAMETERS},
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    existing: dict[str, Any] | None = None
    if destination.exists():
        try:
            candidate = json.loads(destination.read_text("utf-8"))
            if _same_plan(candidate, plan, dataset_hash, tool_schema_hash):
                existing = candidate
        except (OSError, ValueError, json.JSONDecodeError):
            existing = None
    # Runs com "error" transiente (timeout, crédito esgotado, 5xx) ficam fora do
    # conjunto concluído para que o resume as reexecute; erros permanentes (400
    # determinístico do provider) contam como concluídos e não são repetidos.
    completed_keys = {
        (result["model"], run["mode"], run["repetition"], run["case_id"])
        for result in (existing or {}).get("results", [])
        for run in result.get("runs", [])
        if not run.get("error") or run.get("error_permanent")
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
            "benchmark_version": config.version,
            "created_at": datetime.now(UTC).isoformat(),
            "dataset_hash": dataset_hash,
            "tool_schema_hash": tool_schema_hash,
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
            model_runs: list[dict[str, Any]] = [
                run
                for run in (previous_result or {}).get("runs", [])
                if (model, run["mode"], run["repetition"], run["case_id"])
                in completed_keys
            ]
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
                            llm_calls = [_call_telemetry(raw, phase="routing")]
                            raw_decision = {
                                "tool": decision.get("tool"),
                                "arguments": decision.get("arguments") or {},
                            }
                            decision, semantic_override = _apply_semantic_policy(
                                case["query"],
                                case.get("context"),
                                decision,
                                tools.analytics.semantic_layer(),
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
                            llm_calls.append(_call_telemetry(answer_raw, phase="answer"))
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
                                llm_calls.append(
                                    _call_telemetry(
                                        repair_raw, phase="repair", attempt=repair_attempts
                                    )
                                )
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
                                    "llm_calls": llm_calls,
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
                            # 400 é determinístico (ex.: grammar do Opus grande demais
                            # para a Anthropic): repetir não muda o resultado, então o
                            # resume não o reexecuta. Crédito/timeout/5xx são transientes.
                            permanent = (
                                isinstance(exc, httpx.HTTPStatusError)
                                and exc.response.status_code == 400
                            )
                            model_runs.append(
                                {
                                    "case_id": case["id"],
                                    "category": case["category"],
                                    "mode": mode,
                                    "repetition": repetition,
                                    "error_permanent": permanent,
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


def list_benchmark_models(
    config_path: Path | None = None, timeout: float = 10.0
) -> list[dict[str, Any]]:
    """List local models or describe the configured remote roster."""
    config = load_benchmark_config(config_path=config_path)
    if config.provider == "ollama":
        client = OllamaBenchmarkClient(config.base_url, timeout=timeout)
        try:
            return [
                {"name": name, "size_bytes": item.get("size"), "digest": item.get("digest")}
                for name, item in sorted(client.catalog().items())
            ]
        finally:
            client.close()
    if config.provider != "openrouter":
        raise ValueError(f"Unsupported benchmark provider: {config.provider}")
    headers: dict[str, str] = {}
    key_name = config.api_key_env or "OPENROUTER_API_KEY"
    if api_key := os.getenv(key_name):
        headers["Authorization"] = f"Bearer {api_key}"
    response = httpx.get(f"{config.base_url}/models", headers=headers, timeout=timeout)
    response.raise_for_status()
    catalog = {item["id"]: item for item in response.json().get("data", [])}
    return [
        {
            "name": name,
            "available": name in catalog,
            "context_length": catalog.get(name, {}).get("context_length"),
            "supported_parameters": catalog.get(name, {}).get("supported_parameters", []),
            "pricing": catalog.get(name, {}).get("pricing"),
        }
        for name in config.models
    ]
