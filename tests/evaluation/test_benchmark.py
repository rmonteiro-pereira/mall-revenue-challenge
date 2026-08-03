from shopping_ai.evaluation.benchmark import (
    _apply_semantic_policy,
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
            "tool": "get_historical_metrics",
            "arguments": {"metric": "sales_per_sqm", "month_number": "None"},
        },
    )
    assert cleaned["arguments"] == {"metric": "sales_per_sqm"}
    assert reason == "argument_normalization"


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


def test_heavy_benchmark_uses_the_same_behavioral_golden() -> None:
    config = load_benchmark_config()
    assert config.dataset.name == "agent_cases.jsonl"
    assert len(config.dataset.read_text(encoding="utf-8").splitlines()) == 36
    schema = _decision_schema()
    historical = next(
        choice
        for choice in schema["oneOf"]
        if choice["properties"]["tool"].get("const") == "get_historical_metrics"
    )
    assert "metric" in historical["properties"]["arguments"]["properties"]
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
