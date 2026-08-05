from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from shopping_ai.agent.contracts import AgentRequest
from shopping_ai.agent.guards import validate_numeric_grounding
from shopping_ai.agent.service import AgentService
from shopping_ai.agent.tools import AgentTools
from shopping_ai.analytics.service import AnalyticsService
from shopping_ai.modeling.service import PredictionService
from shopping_ai.settings import Settings

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def _brl_per_sqm(value: float) -> str:
    formatted = f"{value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {formatted}/m²"


def test_historical_answer_has_tool_evidence() -> None:
    settings = Settings(root=REPOSITORY_ROOT)
    service = AgentService(AgentTools(AnalyticsService(settings), PredictionService(settings)))
    response = asyncio.run(service.query(AgentRequest(query="Qual foi a média de vendas?")))

    assert response.answer_type == "historical"
    assert response.tool_calls[0].name == "query_business_metrics"
    assert response.evidence


def test_out_of_scope_question_is_refused() -> None:
    service = AgentService(AgentTools(AnalyticsService(Settings(root=REPOSITORY_ROOT))))
    response = asyncio.run(service.query(AgentRequest(query="Quem ganhou a Copa do Mundo?")))
    assert response.answer_type == "refusal"
    assert not response.tool_calls


def test_capability_and_social_questions_receive_natural_answers() -> None:
    service = AgentService(AgentTools(AnalyticsService(Settings(root=REPOSITORY_ROOT))))

    capability = asyncio.run(service.query(AgentRequest(query="O que você faz?")))
    feeling = asyncio.run(service.query(AgentRequest(query="E como você se sente sobre isso?")))

    assert capability.answer_type == "explanation"
    assert "Shopping Intelligence" in capability.answer
    assert "histórico" in capability.answer
    assert not capability.tool_calls
    assert feeling.answer_type == "explanation"
    assert "não tenho sentimentos" in feeling.answer
    assert not feeling.tool_calls


def test_elliptical_follow_up_reuses_previous_period() -> None:
    settings = Settings(root=REPOSITORY_ROOT)
    service = AgentService(AgentTools(AnalyticsService(settings), PredictionService(settings)))
    response = asyncio.run(
        service.query(
            AgentRequest(
                query="Especificamente da loja Joias Elegance?",
                context={"conversation": ["Qual é a média de vendas em julho?"]},
            )
        )
    )

    assert response.answer_type == "historical"
    assert response.tool_calls[0].arguments["month_number"] == 7
    assert response.tool_calls[0].arguments["store_id"] == "store_joias_elegance"
    assert response.tool_calls[0].result["count"] == 1


def test_follow_up_month_overrides_previous_month() -> None:
    settings = Settings(root=REPOSITORY_ROOT)
    service = AgentService(AgentTools(AnalyticsService(settings), PredictionService(settings)))
    response = asyncio.run(
        service.query(
            AgentRequest(
                query="E em março?",
                context={"conversation": ["Médias das lojas em julho, por favor"]},
            )
        )
    )

    assert response.answer_type == "historical"
    assert response.tool_calls[0].arguments["month_number"] == 3
    assert response.tool_calls[0].result["count"] == 10
    assert "Em março" in response.answer
    assert _brl_per_sqm(response.tool_calls[0].result["mean"]) in response.answer


def test_follow_up_inherits_metric_across_multiple_turns() -> None:
    settings = Settings(root=REPOSITORY_ROOT)
    service = AgentService(AgentTools(AnalyticsService(settings), PredictionService(settings)))
    response = asyncio.run(
        service.query(
            AgentRequest(
                query="Agora em dezembro?",
                history=[
                    {"role": "user", "content": "Qual foi o aluguel médio em julho?"},
                    {"role": "assistant", "content": "O aluguel médio foi informado."},
                    {"role": "user", "content": "E na Tech Center?"},
                    {"role": "assistant", "content": "O valor da loja foi informado."},
                ],
            )
        )
    )

    arguments = response.tool_calls[0].arguments
    assert arguments["metric"] == "rent_per_sqm"
    assert arguments["month_number"] == 12
    assert arguments["store_id"] == "store_tech_center"


def test_composer_provider_receives_structured_conversation_history() -> None:
    class RecordingProvider:
        history: list[dict[str, str]] | None = None

        async def select_tool(
            self,
            query: str,
            tools: list[str],
            history: list[dict[str, str]] | None = None,
        ) -> tuple[str, dict[str, Any]]:
            raise AssertionError("Routing must remain deterministic")

        async def compose(
            self,
            query: str,
            tool_name: str,
            payload: dict[str, Any],
            history: list[dict[str, str]] | None = None,
        ) -> str:
            self.history = history
            return "A consulta foi concluída com base nos dados históricos publicados."

    provider = RecordingProvider()
    settings = Settings(root=REPOSITORY_ROOT)
    service = AgentService(
        AgentTools(AnalyticsService(settings), PredictionService(settings)),
        provider=provider,
    )
    response = asyncio.run(
        service.query(
            AgentRequest(
                query="E em março?",
                history=[
                    {"role": "user", "content": "Qual foi a média em julho?"},
                    {"role": "assistant", "content": "Em julho, a média foi informada."},
                ],
            )
        )
    )

    assert response.answer_type == "historical"
    assert provider.history == [
        {"role": "user", "content": "Qual foi a média em julho?"},
        {"role": "assistant", "content": "Em julho, a média foi informada."},
    ]


def test_numeric_guard_rejects_number_missing_from_tool_payload() -> None:
    valid, unsupported = validate_numeric_grounding("O resultado foi 999,00.", {"value": 123.0})
    assert not valid
    assert unsupported == [999.0]


def test_numeric_guard_understands_brazilian_grouping_and_ignores_list_ordinals() -> None:
    valid, unsupported = validate_numeric_grounding(
        "1. Joias: R$ 2.664,34/m²\n2. Tech: R$ 2.430,49/m²",
        {"ranking": [{"value": 2664.34}, {"value": 2430.49}]},
    )
    assert valid
    assert unsupported == []


def test_numeric_guard_accepts_full_precision_and_numbers_from_question() -> None:
    valid, unsupported = validate_numeric_grounding(
        "O MAE exato é 112.44999474249256 e o cenário solicitado é 10%.",
        {"question": "Simule 10%", "result": {"mae": 112.44999474249256}},
    )
    assert valid
    assert unsupported == []


def test_numeric_guard_ignores_digits_embedded_in_model_identifiers() -> None:
    valid, unsupported = validate_numeric_grounding(
        "Modelo bayesian_ridge-train_4316c6e35a264104ad14c32bcca68335.",
        {},
    )
    assert valid
    assert unsupported == []


def test_missing_prediction_slots_are_a_clarification_not_a_refusal() -> None:
    settings = Settings(root=REPOSITORY_ROOT)
    service = AgentService(AgentTools(AnalyticsService(settings), PredictionService(settings)))

    response = asyncio.run(service.query(AgentRequest(query="Faça uma previsão para mim.")))

    assert response.answer_type == "clarification"
    assert not response.tool_calls
    assert "loja e mês" in response.answer


def test_metric_correction_uses_the_last_non_negated_measure() -> None:
    settings = Settings(root=REPOSITORY_ROOT)
    service = AgentService(AgentTools(AnalyticsService(settings), PredictionService(settings)))
    history = [
        {"role": "user", "content": "Qual foi o aluguel da Tech Center em dezembro?"},
        {"role": "assistant", "content": "O aluguel foi consultado."},
    ]

    response = asyncio.run(
        service.query(AgentRequest(query="Não aluguel; fluxo.", history=history))
    )

    assert response.tool_calls[0].arguments == {
        "analysis": "summary",
        "metric": "visitor_flow_thousands",
        "store_id": "store_tech_center",
        "month_number": 12,
    }


def test_progressive_prediction_collects_store_and_month_across_turns() -> None:
    settings = Settings(root=REPOSITORY_ROOT)
    service = AgentService(AgentTools(AnalyticsService(settings), PredictionService(settings)))
    history = [
        {"role": "user", "content": "Faça uma previsão para mim."},
        {"role": "assistant", "content": "Qual loja e mês?"},
        {"role": "user", "content": "Para julho."},
        {"role": "assistant", "content": "Qual loja?"},
    ]

    response = asyncio.run(
        service.query(AgentRequest(query="Joias Elegance.", history=history))
    )

    assert response.answer_type == "predictive"
    assert response.tool_calls[0].name == "predict_sales"
    assert response.tool_calls[0].arguments["store_id"] == "store_joias_elegance"
    assert response.tool_calls[0].arguments["month_number"] == 7


def test_expired_anaphora_requests_clarification_instead_of_aggregating() -> None:
    settings = Settings(root=REPOSITORY_ROOT)
    service = AgentService(AgentTools(AnalyticsService(settings), PredictionService(settings)))
    history = [
        {"role": "user", "content": "Quanto o PCA explica?"},
        {"role": "assistant", "content": "A variância foi explicada."},
        {"role": "user", "content": "Qual é o MAE?"},
        {"role": "assistant", "content": "O MAE foi informado."},
    ]

    response = asyncio.run(
        service.query(
            AgentRequest(
                query="Volte àquela loja e àquele mês: qual era o aluguel?",
                history=history,
            )
        )
    )

    assert response.answer_type == "clarification"
    assert not response.tool_calls
    assert "sem adivinhar" in response.answer


def test_entity_breakdown_is_compiled_from_semantic_ontology() -> None:
    settings = Settings(root=REPOSITORY_ROOT)
    service = AgentService(AgentTools(AnalyticsService(settings), PredictionService(settings)))

    response = asyncio.run(
        service.query(AgentRequest(query="Compare a média de vendas por categoria."))
    )

    assert response.answer_type == "historical"
    assert response.tool_calls[0].arguments == {
        "analysis": "dimension_breakdown",
        "metric": "sales_per_sqm",
        "group_by": "category",
    }
    labels = {
        group["label"] for group in response.tool_calls[0].result["groups"]
    }
    assert labels
    assert all(label in response.answer for label in labels)


def test_entity_alias_resolves_to_category_filter() -> None:
    settings = Settings(root=REPOSITORY_ROOT)
    service = AgentService(AgentTools(AnalyticsService(settings), PredictionService(settings)))

    response = asyncio.run(
        service.query(AgentRequest(query="Qual é o fluxo médio do segmento de alimentação?"))
    )

    assert response.tool_calls[0].arguments == {
        "analysis": "summary",
        "metric": "visitor_flow_thousands",
        "store_category": "food",
    }


def test_hallucinated_provider_number_falls_back_to_grounded_answer() -> None:
    class HallucinatingProvider:
        async def select_tool(self, query, tools, history=None):
            raise AssertionError("Routing must remain deterministic")

        async def compose(self, query, tool_name, payload, history=None):
            return "A média foi R$ 9.999,00/m²."

    settings = Settings(root=REPOSITORY_ROOT)
    service = AgentService(
        AgentTools(AnalyticsService(settings), PredictionService(settings)),
        provider=HallucinatingProvider(),
    )

    response = asyncio.run(
        service.query(AgentRequest(query="Qual foi a média de vendas por metro quadrado?"))
    )

    assert response.answer_type == "historical"
    assert "9.999" not in response.answer
    assert _brl_per_sqm(response.tool_calls[0].result["mean"]) in response.answer


def test_provider_implementation_jargon_falls_back_to_natural_answer() -> None:
    class JargonProvider:
        async def select_tool(self, query, tools, history=None):
            raise AssertionError("Routing must remain deterministic")

        async def compose(self, query, tool_name, payload, history=None):
            return "O campo sales_per_sqm tem a média consultada."

    settings = Settings(root=REPOSITORY_ROOT)
    service = AgentService(
        AgentTools(AnalyticsService(settings), PredictionService(settings)),
        provider=JargonProvider(),
    )
    response = asyncio.run(
        service.query(AgentRequest(query="Qual foi a média de vendas por metro quadrado?"))
    )

    assert "sales_per_sqm" not in response.answer
    assert "vendas por metro quadrado" in response.answer
