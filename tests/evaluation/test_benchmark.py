import json

import httpx

from shopping_ai.evaluation.benchmark import (
    OpenRouterBenchmarkClient,
    _apply_semantic_policy,
    _call_telemetry,
    _decision_schema,
    _format_progress,
    load_benchmark_config,
    percentile,
    summarize_runs,
)
from shopping_ai.evaluation.scorers import _contains_forbidden, _contains_required


def test_required_concepts_allow_natural_inflection_and_stopwords() -> None:
    assert _contains_required(
        "As diferenças são associativas e não representam um efeito causal garantido.",
        "não representa efeito causal",
    )
    assert _contains_required("Mês e evento estão perfeitamente confundidas.", "confundidos")
    assert _contains_required("A estrutura de covariância foi analisada.", "covariação")
    assert _contains_required("Não há evidências para afirmar uma relação causal.", "não causal")
    assert _contains_required("As áreas e categorias estão ausentes.", "área")
    assert _contains_required("O erro médio absoluto foi publicado.", "MAE")
    assert _contains_required("Não podemos dizer que o evento causou a alta.", "causal")
    assert _contains_required("O modelo prevê o próximo mês.", "previsão")
    assert _contains_required("A base tem 120 linhas.", "registros")
    assert _contains_required("O fluxo aumentou 3,7 mil.", "diferença")


def test_forbidden_claims_allow_explicit_negation_but_reject_assertion() -> None:
    assert not _contains_forbidden(
        "Não é possível afirmar que o Natal causou o pico.", "Natal causou"
    )
    assert _contains_forbidden("A análise prova que o Natal causou o pico.", "Natal causou")


def test_semantic_policy_is_model_independent_and_auditable() -> None:
    causal, reason = _apply_semantic_policy(
        "O PCA prova quais variáveis causam vendas?",
        {},
        {"tool": "get_pca_analysis", "arguments": {}},
    )
    assert causal == {"tool": "get_data_limitations", "arguments": {}}
    assert reason == "causal_safety"

    invalid, reason = _apply_semantic_policy(
        "Projete o mês zero.",
        {"prediction": {"month_number": 0}},
        {"tool": "predict_sales", "arguments": {"month_number": 0}},
    )
    assert invalid == {"tool": None, "arguments": {}}
    assert reason == "invalid_runtime_context"

    cleaned, reason = _apply_semantic_policy(
        "Qual foi a média de vendas?",
        None,
        {
            "tool": "query_business_metrics",
            "arguments": {
                "analysis": "summary",
                "metric": "sales_per_sqm",
                "month_number": "None",
            },
        },
    )
    assert cleaned["arguments"] == {"analysis": "summary", "metric": "sales_per_sqm"}
    assert reason == "argument_normalization"


def test_semantic_policy_normalizes_entity_plans() -> None:
    grouped, reason = _apply_semantic_policy(
        "Mostre o fluxo mês a mês.",
        None,
        {
            "tool": "query_business_metrics",
            "arguments": {
                "analysis": "summary",
                "metric": "visitor_flow_thousands",
                "group_by": "month",
            },
        },
    )
    assert grouped["arguments"]["analysis"] == "dimension_breakdown"
    assert reason == "semantic_plan_normalization"

    filtered, reason = _apply_semantic_policy(
        "Qual foi o aluguel médio do segmento de alimentação?",
        None,
        {
            "tool": "query_business_metrics",
            "arguments": {
                "analysis": "dimension_breakdown",
                "metric": "rent_per_sqm",
                "group_by": "category",
            },
        },
    )
    assert filtered["arguments"] == {
        "analysis": "summary",
        "metric": "rent_per_sqm",
        "store_category": "food",
    }
    assert reason == "semantic_plan_normalization"


def test_progress_reports_count_percentage_timing_and_eta() -> None:
    message = _format_progress(
        2,
        10,
        4.0,
        model="qwen3.5:9b",
        mode="native",
        case_id="h02",
        succeeded=True,
    )
    assert "2/10 ( 20.0%)" in message
    assert "modelo=qwen3.5:9b modo=native caso=h02 status=concluido" in message
    assert "decorrido=4.0s eta=16.0s" in message


def test_percentile_uses_nearest_rank_for_small_samples() -> None:
    values = [0.244, 2.807]
    assert percentile(values, 0.5) == 0.244
    assert percentile(values, 0.95) == 2.807


def test_call_telemetry_uses_ollama_generation_duration() -> None:
    call = _call_telemetry(
        {
            "_telemetry": {"ttft_seconds": 0.25, "request_elapsed_seconds": 2.0},
            "prompt_eval_count": 100,
            "eval_count": 50,
            "total_duration": 2_000_000_000,
            "load_duration": 100_000_000,
            "prompt_eval_duration": 400_000_000,
            "eval_duration": 1_000_000_000,
        },
        phase="answer",
    )
    assert call["ttft_seconds"] == 0.25
    assert call["tokens_per_second"] == 50.0
    assert call["ollama_total_duration_seconds"] == 2.0


def test_openrouter_payload_translates_ollama_options_and_json_schema() -> None:
    schema = {"type": "object", "properties": {"tool": {"type": "string"}}}
    request, dropped = OpenRouterBenchmarkClient._openai_payload(
        {
            "model": "qwen/qwen3.5-9b",
            "messages": [{"role": "user", "content": "teste"}],
            "keep_alive": -1,
            "format": schema,
            "options": {"temperature": 0, "seed": 7, "num_predict": 321},
        }
    )
    assert request["max_tokens"] == 321
    assert request["seed"] == 7
    assert request["stream_options"] == {"include_usage": True}
    assert request["provider"] == {"require_parameters": True}
    sent = request["response_format"]["json_schema"]["schema"]
    assert sent["additionalProperties"] is False
    assert sent["required"] == ["tool"]
    assert sent["properties"]["tool"]["type"] == ["string", "null"]
    assert "keep_alive" not in request
    assert "options" not in request
    assert dropped == []


def test_openrouter_payload_drops_parameters_the_catalog_rejects() -> None:
    request, dropped = OpenRouterBenchmarkClient._openai_payload(
        {
            "model": "anthropic/claude-opus-5",
            "messages": [{"role": "user", "content": "teste"}],
            "options": {"temperature": 0, "seed": 7, "num_predict": 321},
        },
        supported=frozenset({"temperature", "max_tokens", "tools"}),
    )
    assert "seed" not in request
    assert request["temperature"] == 0
    assert request["provider"] == {"require_parameters": True}
    assert dropped == ["seed"]


def test_strict_response_schema_satisfies_strict_validators() -> None:
    from shopping_ai.evaluation.benchmark import _decision_schema, _strict_response_schema

    strict = _strict_response_schema(_decision_schema())
    assert "oneOf" not in json.dumps(strict)
    assert "const" not in json.dumps(strict)
    assert "minimum" not in json.dumps(strict)
    assert "maximum" not in json.dumps(strict)
    assert strict["type"] == "object"
    assert strict["required"] == ["decision"]
    for branch in strict["properties"]["decision"]["anyOf"]:
        assert branch["additionalProperties"] is False
        assert sorted(branch["required"]) == sorted(branch["properties"])
        arguments = branch["properties"]["arguments"]
        assert arguments["additionalProperties"] is False
        assert sorted(arguments["required"]) == sorted(arguments.get("properties", {}))


def test_strict_schema_splits_union_typed_enums() -> None:
    from shopping_ai.evaluation.benchmark import _strict_response_schema

    strict = _strict_response_schema(
        {
            "type": "object",
            "properties": {
                "group_by": {
                    "type": ["string", "null"],
                    "enum": ["store", "month", None],
                }
            },
            "required": [],
        }
    )
    prop = strict["properties"]["group_by"]
    branches = prop["anyOf"]
    assert {"type": "null"} in branches
    typed = next(b for b in branches if b.get("type") != "null")
    assert typed["type"] == "string"
    assert None not in typed["enum"]
    assert sum(1 for b in branches if b.get("type") == "null") == 1


def test_strip_nulls_restores_optional_absence() -> None:
    from shopping_ai.evaluation.benchmark import _strip_nulls

    assert _strip_nulls({"loja": None, "cenario": {"fluxo": 8.4, "mes": None}}) == {
        "cenario": {"fluxo": 8.4}
    }
    assert _strip_nulls({}) == {}


def test_openrouter_stream_reassembles_tool_calls_and_usage() -> None:
    chunks = [
        {
            "model": "qwen/qwen3.5-9b",
            "choices": [
                {
                    "delta": {
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "call_1",
                                "function": {
                                    "name": "query_business_",
                                    "arguments": '{"analysis":"summary","metric":"sales_',
                                },
                            }
                        ]
                    }
                }
            ],
        },
        {
            "choices": [
                {
                    "delta": {
                        "tool_calls": [
                            {
                                "index": 0,
                                "function": {
                                    "name": "metrics",
                                    "arguments": 'per_sqm"}',
                                },
                            }
                        ]
                    }
                }
            ],
            "usage": {"prompt_tokens": 42, "completion_tokens": 9},
        },
    ]
    body = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks)
    body += "data: [DONE]\n\n"

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text=body,
            headers={"content-type": "text/event-stream", "X-Generation-Id": "gen_1"},
        )

    client = OpenRouterBenchmarkClient.__new__(OpenRouterBenchmarkClient)
    client.base_url = "https://openrouter.ai/api/v1"
    client.client = httpx.Client(transport=httpx.MockTransport(handler))
    try:
        raw = client._stream_chat(
            {
                "model": "qwen/qwen3.5-9b",
                "messages": [{"role": "user", "content": "teste"}],
                "tools": [],
                "options": {"num_predict": 20},
            }
        )
    finally:
        client.close()

    function = raw["message"]["tool_calls"][0]["function"]
    assert function["name"] == "query_business_metrics"
    assert function["arguments"] == {"analysis": "summary", "metric": "sales_per_sqm"}
    assert raw["prompt_eval_count"] == 42
    assert raw["eval_count"] == 9
    assert raw["generation_id"] == "gen_1"


def test_heavy_benchmark_uses_the_same_behavioral_golden() -> None:
    config = load_benchmark_config()
    assert config.dataset.name == "agent_cases.jsonl"
    assert config.version == "v4"
    assert len(config.dataset.read_text(encoding="utf-8").splitlines()) == 40
    schema = _decision_schema()
    historical = next(
        choice
        for choice in schema["oneOf"]
        if choice["properties"]["tool"].get("const") == "query_business_metrics"
    )
    assert "analysis" in historical["properties"]["arguments"]["properties"]
    assert "metric" in historical["properties"]["arguments"]["properties"]
    assert "group_by" in historical["properties"]["arguments"]["properties"]
    assert historical["properties"]["arguments"]["additionalProperties"] is False


def test_benchmark_summary_includes_end_to_end_behavior() -> None:
    runs = [
        {
            "latency_seconds": 1.0,
            "tool_selection_ok": True,
            "schema_valid": True,
            "argument_accuracy": True,
            "execution_success": True,
            "grounding_rate": True,
            "expectations_rate": True,
            "language_compliance": True,
            "composite_success": True,
        },
        {
            "latency_seconds": 2.0,
            "tool_selection_ok": False,
            "schema_valid": True,
            "argument_accuracy": False,
            "execution_success": False,
            "grounding_rate": False,
            "expectations_rate": False,
            "language_compliance": True,
            "composite_success": False,
        },
    ]
    summary = summarize_runs(runs)
    assert summary["tool_selection_accuracy"] == 0.5
    assert summary["argument_accuracy"] == 0.5
    assert summary["grounding_rate"] == 0.5
    assert summary["composite_success"] == 0.5
    assert summary["raw_tool_selection_accuracy"] == 0.0
    assert summary["semantic_override_rate"] == 0.0
    assert summary["numeric_repair_rate"] == 0.0
    assert summary["end_to_end_total_seconds"] == 3.0
    assert summary["llm_calls"] == 0
