"""Small LangGraph state machine for the controlled agent."""

from __future__ import annotations

import re
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from shopping_ai.agent.contracts import AgentRequest, AgentResponse, ToolCall
from shopping_ai.agent.guards import in_scope, unsupported_data_reason, validate_numeric_grounding
from shopping_ai.agent.tools import AgentTools
from shopping_ai.data.contracts import MONTH_TO_NUMBER
from shopping_ai.providers.llm import LLMProvider


class AgentState(TypedDict, total=False):
    request: AgentRequest
    request_id: str
    tool_name: str
    arguments: dict[str, Any]
    payload: dict[str, Any]
    answer: str
    answer_type: str
    error: str
    response: AgentResponse


def _metric(query: str) -> str:
    text = query.casefold()
    if "aluguel" in text:
        return "rent_per_sqm"
    if "fluxo" in text or "visitante" in text:
        return "visitor_flow_thousands"
    return "sales_per_sqm"


def _filters(query: str, tools: AgentTools) -> dict[str, Any]:
    text = query.casefold()
    arguments: dict[str, Any] = {}
    for store in tools.analytics.stores():
        if store["store_name"].casefold() in text or store["store_id"].casefold() in text:
            arguments["store_id"] = store["store_id"]
            break
    for month, number in MONTH_TO_NUMBER.items():
        if month.casefold() in text:
            arguments["month_number"] = number
            break
    return arguments


def deterministic_route(request: AgentRequest, tools: AgentTools) -> tuple[str, dict[str, Any]]:
    query = request.query.casefold()
    if "limita" in query or "caus" in query or "garant" in query:
        return "get_data_limitations", {}
    if "quantas linhas" in query or "quantos registros" in query or "resumo da base" in query:
        return "get_eda_summary", {}
    if "pca" in query or "componente" in query:
        return "get_pca_analysis", {}
    if "modelo" in query or "mae" in query or "acurácia" in query or "acuracia" in query:
        return "get_model_performance", {}
    if ("compar" in query and "loja" in query) or "ranking" in query or (
        "qual loja" in query and ("mais" in query or "maior" in query)
    ):
        return "compare_stores", {"metric": _metric(query)}
    mentioned_months = [
        number for month, number in MONTH_TO_NUMBER.items() if month.casefold() in query
    ]
    if len(mentioned_months) >= 2 and ("compar" in query or " para " in query):
        return "compare_periods", {
            "month_a": mentioned_months[0],
            "month_b": mentioned_months[1],
            "metric": _metric(query),
        }
    if "compar" in query and ("cenário" in query or "cenario" in query):
        baseline = request.context.get("baseline")
        scenario_a = request.context.get("scenario_a")
        scenario_b = request.context.get("scenario_b")
        if not baseline or not scenario_a or not scenario_b:
            raise ValueError("Scenario comparison requires baseline, scenario_a and scenario_b.")
        return "compare_scenarios", {
            "baseline": baseline,
            "scenario_a": scenario_a,
            "scenario_b": scenario_b,
        }
    if "simul" in query or ("%" in query and "fluxo" in query):
        baseline = request.context.get("baseline")
        scenario = request.context.get("scenario")
        if baseline and not scenario:
            match = re.search(r"([-+]?\d+(?:[.,]\d+)?)\s*%", query)
            if match:
                change = float(match.group(1).replace(",", "."))
                scenario = dict(baseline)
                scenario["visitor_flow_thousands"] *= 1 + change / 100
        if not baseline or not scenario:
            raise ValueError(
                "Simulation requires baseline and scenario inputs in the request context."
            )
        return "simulate_scenario", {"baseline": baseline, "scenario": scenario}
    if ("explica" in query or "explique" in query) and (
        "previs" in query or "proje" in query
    ):
        prediction = request.context.get("prediction")
        if not prediction:
            raise ValueError("Prediction explanation requires a prediction context.")
        return "explain_prediction", prediction
    if "previs" in query or "proje" in query or "prevej" in query:
        prediction = request.context.get("prediction")
        if not prediction:
            raise ValueError(
                "Prediction requires store, month, rent, visitor flow and event "
                "in the request context."
            )
        return "predict_sales", prediction
    return "get_historical_metrics", {"metric": _metric(query), **_filters(query, tools)}


def _deterministic_answer(name: str, payload: dict[str, Any]) -> tuple[str, str]:
    if name == "get_historical_metrics":
        return (
            f"A média observada foi {payload['mean']:.2f}, com mínimo de {payload['minimum']:.2f} "
            f"e máximo de {payload['maximum']:.2f}, em {payload['count']} registros.",
            "historical",
        )
    if name == "compare_stores":
        first, last = payload["ranking"][0], payload["ranking"][-1]
        return (
            f"{first['store_name']} lidera com {first['value']:.2f}; "
            f"{last['store_name']} tem {last['value']:.2f} na mesma métrica.",
            "historical",
        )
    if name == "compare_periods":
        return (
            f"A diferença entre os períodos é {payload['absolute_difference']:.2f}, "
            f"ou {payload['percentage_difference']:.2f}%.",
            "historical",
        )
    if name == "predict_sales":
        low, high = payload["prediction_interval"]
        return (
            f"A previsão é {payload['value']:.2f} por metro quadrado, com intervalo "
            f"empírico entre {low:.2f} e {high:.2f}. As premissas do cenário foram "
            "mantidas explicitamente.",
            "predictive",
        )
    if name == "simulate_scenario":
        return (
            f"O cenário muda a previsão em {payload['absolute_difference']:.2f}, "
            f"uma variação associativa de {payload['percentage_difference']:.2f}%. "
            "Isso não representa efeito causal garantido.",
            "simulation",
        )
    if name == "compare_scenarios":
        return (
            "A diferença prevista entre os dois cenários é "
            f"{payload['difference_between_scenarios']:.2f}. "
            "A comparação não representa efeito causal garantido.",
            "simulation",
        )
    if name == "explain_prediction":
        prediction = payload["prediction"]
        return (
            f"A previsão explicada é {prediction['value']:.2f} por metro quadrado. "
            "As importâncias são globais e não causais.",
            "explanation",
        )
    if name == "get_model_performance":
        champion = payload["metadata"]
        row = next(
            item for item in payload["leaderboard"] if item["model"] == champion["model_name"]
        )
        return (
            f"O modelo selecionado é {champion['model_name']}, com MAE de {row['mae']:.2f}.",
            "explanation",
        )
    if name == "get_pca_analysis":
        first = payload["explained_variance"][0]
        explained = 100 * first["explained_variance_ratio"]
        return (
            f"O primeiro componente explica {explained:.2f}% da variância. "
            "PCA descreve covariação e não mede importância causal.",
            "explanation",
        )
    if name == "get_eda_summary":
        rows = payload["rows"]
        stores = payload["stores"]
        months = payload["months"]
        return (
            f"A base possui {rows} registros, {stores} lojas e {months} meses.",
            "historical",
        )
    return (
        "A base não contém área das lojas, portanto não calcula receita absoluta. "
        "Há somente um ciclo anual, e mês e evento estão perfeitamente confundidos. "
        "As relações apresentadas são associativas, não causais, e não permitem "
        "estimar retorno garantido.",
        "explanation",
    )


def build_agent_graph(tools: AgentTools, provider: LLMProvider | None = None):
    async def scope_guard(state: AgentState) -> AgentState:
        unsupported = unsupported_data_reason(state["request"].query)
        if unsupported:
            return {**state, "error": unsupported}
        if not in_scope(state["request"].query):
            return {**state, "error": "A pergunta está fora do domínio de desempenho do shopping."}
        return state

    async def route(state: AgentState) -> AgentState:
        try:
            if provider:
                name, arguments = await provider.select_tool(
                    state["request"].query, list(tools.registry())
                )
            else:
                name, arguments = deterministic_route(state["request"], tools)
            return {**state, "tool_name": name, "arguments": arguments}
        except Exception as exc:
            return {**state, "error": str(exc)}

    def execute(state: AgentState) -> AgentState:
        if state.get("error"):
            return state
        try:
            payload = tools.execute(state["tool_name"], state.get("arguments"))
            return {**state, "payload": payload}
        except ValidationError:
            return {
                **state,
                "error": "A ferramenta recusou os argumentos porque violam o contrato de entrada.",
            }
        except Exception as exc:
            return {**state, "error": str(exc)}

    async def compose(state: AgentState) -> AgentState:
        if state.get("error"):
            return state
        answer_type: str
        if provider:
            answer = await provider.compose(
                state["request"].query, state["tool_name"], state["payload"]
            )
            _, answer_type = _deterministic_answer(state["tool_name"], state["payload"])
        else:
            answer, answer_type = _deterministic_answer(state["tool_name"], state["payload"])
        grounded, unsupported = validate_numeric_grounding(answer, state["payload"])
        if not grounded:
            return {**state, "error": f"Numeric grounding failed for values: {unsupported}"}
        return {**state, "answer": answer, "answer_type": answer_type}

    def finalize(state: AgentState) -> AgentState:
        if state.get("error"):
            attempted = []
            if state.get("tool_name"):
                attempted = [
                    ToolCall(
                        name=state["tool_name"],
                        arguments=state.get("arguments", {}),
                        result={"error": state["error"]},
                    )
                ]
            response = AgentResponse(
                answer=state["error"],
                answer_type="refusal",
                tool_calls=attempted,
                request_id=state["request_id"],
            )
            return {**state, "response": response}
        payload = state["payload"]
        model_version = payload.get("model_version")
        uncertainty = {}
        limitations = payload.get("limitations", [])
        evidence = payload.get("evidence", [])
        out_of_distribution = bool(payload.get("out_of_distribution", False))
        if state["tool_name"] == "simulate_scenario":
            model_version = payload["scenario"].get("model_version")
            uncertainty = {"prediction_interval": payload["scenario"].get("prediction_interval")}
            limitations = payload["scenario"].get("limitations", [])
            evidence = [
                *payload["baseline"].get("evidence", []),
                *payload["scenario"].get("evidence", []),
            ]
            out_of_distribution = payload["scenario"].get("out_of_distribution", False)
        elif state["tool_name"] == "explain_prediction":
            prediction = payload["prediction"]
            model_version = prediction.get("model_version")
            uncertainty = {"prediction_interval": prediction.get("prediction_interval")}
            limitations = [*prediction.get("limitations", []), *payload.get("limitations", [])]
            evidence = prediction.get("evidence", [])
            out_of_distribution = prediction.get("out_of_distribution", False)
        elif "prediction_interval" in payload:
            uncertainty = {"prediction_interval": payload["prediction_interval"]}
        response = AgentResponse(
            answer=state["answer"],
            answer_type=state["answer_type"],
            evidence=evidence,
            assumptions=payload.get("assumptions", []),
            tool_calls=[
                ToolCall(name=state["tool_name"], arguments=state["arguments"], result=payload)
            ],
            model_version=model_version,
            uncertainty=uncertainty,
            limitations=limitations,
            out_of_distribution=out_of_distribution,
            request_id=state["request_id"],
        )
        return {**state, "response": response}

    graph = StateGraph(AgentState)
    graph.add_node("scope_guard", scope_guard)
    graph.add_node("route", route)
    graph.add_node("execute", execute)
    graph.add_node("compose", compose)
    graph.add_node("finalize", finalize)
    graph.add_edge(START, "scope_guard")
    graph.add_conditional_edges(
        "scope_guard", lambda state: "finalize" if state.get("error") else "route"
    )
    graph.add_edge("route", "execute")
    graph.add_edge("execute", "compose")
    graph.add_edge("compose", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile()
