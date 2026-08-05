"""Small LangGraph state machine for the controlled agent."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from shopping_ai.agent.contracts import AgentRequest, AgentResponse, AnswerType, ToolCall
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
    answer_type: AnswerType
    error: str
    error_type: str
    response: AgentResponse


class ClarificationNeeded(ValueError):
    """Signal that the request is in scope but lacks required premises."""


IMPLEMENTATION_JARGON = re.compile(
    r"\b(?:sales_per_sqm|rent_per_sqm|visitor_flow_thousands|req_[a-z0-9]+)\b"
)


def _conversational_answer(query: str) -> str | None:
    """Handle social and capability questions without invoking analytical tools."""
    normalized = query.casefold().strip()
    capability_pattern = (
        r"\b(o que (?:vc|você) faz|quem (?:é|e) (?:vc|você)|"
        r"para que (?:vc|você) serve|no que (?:vc|você) (?:ajuda|pode ajudar)|"
        r"o que (?:vc|você) consegue (?:fazer|investigar)|tipos? de análise)\b"
    )
    if re.search(capability_pattern, normalized):
        return (
            "Sou o assistente analítico do Shopping Intelligence. Posso consultar o histórico "
            "de vendas, fluxo e aluguel, comparar lojas e períodos, explicar PCA e desempenho "
            "dos modelos e, quando você fornece as premissas, calcular previsões e cenários."
        )
    feeling_terms = (
        "como você se sente",
        "como vc se sente",
        "o que você sente",
        "o que vc sente",
    )
    if any(term in normalized for term in feeling_terms):
        return (
            "Eu não tenho sentimentos, mas posso ajudar a interpretar esse resultado com calma "
            "e senso crítico. Se quiser, posso explicar o que ele significa para o shopping e "
            "quais limitações devem ser consideradas."
        )
    if re.fullmatch(r"(?:oi|olá|ola|bom dia|boa tarde|boa noite)[!,.? ]*", normalized):
        return (
            "Olá! Posso ajudar com vendas por metro quadrado, fluxo, aluguel, desempenho das "
            "lojas, PCA, modelos preditivos e simulações. O que você gostaria de investigar?"
        )
    if re.fullmatch(r"(?:obrigad[oa]|valeu|muito obrigad[oa])[!,.? ]*", normalized):
        return "Por nada! Quando quiser, podemos explorar outro indicador ou cenário do shopping."
    return None


def _contextual_query(request: AgentRequest) -> str:
    """Complete short follow-ups with the previous user question for routing and filters."""
    query = request.query.strip()
    normalized = query.casefold()
    follow_up = normalized.startswith(
        (
            "e ",
            "mas ",
            "agora ",
            "agr ",
            "então ",
            "entao ",
            "desculpa",
            "não ",
            "nao ",
            "na verdade",
            "troque ",
            "especificamente",
            "nessa",
            "nesta",
            "para essa",
            "quanto a",
            "para ",
            "de volta",
            "volte ",
        )
    )
    previous_queries = _previous_user_queries(request)
    if follow_up and previous_queries:
        return " ".join([*previous_queries[-3:], query])
    return query


def _is_follow_up(query: str) -> bool:
    normalized = query.casefold().strip()
    return normalized.startswith(
        (
            "e ",
            "mas ",
            "agora ",
            "agr ",
            "então ",
            "entao ",
            "desculpa",
            "não ",
            "nao ",
            "na verdade",
            "troque ",
            "use ",
            "faça a mesma",
            "faca a mesma",
            "especificamente",
            "nessa",
            "nesta",
            "para essa",
            "quanto a",
            "para ",
            "de volta",
            "volte ",
        )
    )


def _mentioned_months(query: str) -> list[int]:
    normalized = query.casefold()
    aliases = {
        "jan": 1,
        "fev": 2,
        "mar": 3,
        "abr": 4,
        "mai": 5,
        "jun": 6,
        "jul": 7,
        "ago": 8,
        "set": 9,
        "out": 10,
        "nov": 11,
        "dez": 12,
    }
    matches = [
        (normalized.find(month.casefold()), number)
        for month, number in MONTH_TO_NUMBER.items()
        if month.casefold() in normalized
    ]
    matches.extend(
        (match.start(), number)
        for alias, number in aliases.items()
        for match in re.finditer(rf"\b{alias}\b(?!\s+por cento)", normalized)
    )
    return [number for _, number in sorted(matches)]


def _explicit_intent(query: str) -> str | None:
    normalized = query.casefold()
    if ("explica" in normalized or "explique" in normalized) and (
        "previs" in normalized or "proje" in normalized
    ):
        return "explain_prediction"
    if (
        "limita" in normalized
        or "caus" in normalized
        or "prova" in normalized
        or "garant" in normalized
        or "promessa" in normalized
        or "experimento" in normalized
        or "necessário medir" in normalized
        or "necessario medir" in normalized
        or "afirmar com segurança" in normalized
        or "afirmar com seguranca" in normalized
    ):
        return "limitations"
    if "por que" in normalized and any(
        term in normalized for term in ("modelo", "previs", "resultado", "nisso")
    ):
        return "explain_prediction"
    if any(term in normalized for term in ("previs", "prever", "prevej", "proje")):
        return "predict"
    if any(
        term in normalized for term in ("quantas linhas", "quantos registros", "resumo da base")
    ):
        return "eda"
    if "pca" in normalized or "componente" in normalized:
        return "pca"
    if "compar" in normalized and ("cenário" in normalized or "cenario" in normalized):
        return "compare_scenarios"
    if "simul" in normalized or ("%" in normalized and "fluxo" in normalized):
        return "simulate"
    if any(term in normalized for term in ("modelo", "mae", "acurácia", "acuracia")):
        return "model"
    if ("compar" in normalized and "loja" in normalized) or "ranking" in normalized:
        return "compare_stores"
    if "qual loja" in normalized and any(
        term in normalized for term in ("mais", "maior", "lidera", "última", "ultima")
    ):
        return "compare_stores"
    if ("compar" in normalized or " contra " in normalized) and _mentioned_months(query):
        return "compare_periods"
    return None


def _route_intent(request: AgentRequest, tools: AgentTools) -> str:
    if intent := _explicit_intent(request.query):
        return intent
    if "prediction" in request.context:
        return "explain_prediction" if "explic" in request.query.casefold() else "predict"
    if {"baseline", "scenario_a", "scenario_b"}.issubset(request.context):
        return "compare_scenarios"
    if {"baseline", "scenario"}.issubset(request.context):
        return "simulate"
    normalized = request.query.casefold()
    if _explicit_metric(request.query, tools) and any(
        term in normalized for term in ("volte", "qual era", "de volta")
    ):
        return "historical"
    if _is_follow_up(request.query) or len(request.query.split()) <= 5:
        previous_queries = _previous_user_queries(request)
        for previous in reversed(previous_queries):
            if intent := _explicit_intent(previous):
                return intent
            previous_normalized = previous.casefold()
            if _explicit_metric(previous, tools) and (
                not _is_follow_up(previous)
                or any(
                    term in previous_normalized
                    for term in ("volte", "qual era", "de volta")
                )
            ):
                return "historical"
    return "historical"


def _comparison_months(request: AgentRequest) -> list[int]:
    months = _mentioned_months(request.query)
    same_months = "mesmos meses" in _semantic_text(request.query)
    if len(months) >= 2:
        return months[:2]
    current_month = months[0] if months else None
    for previous in reversed(_previous_user_queries(request)):
        for month in _mentioned_months(previous):
            if current_month is not None and month != current_month:
                return [month, current_month]
            if month not in months:
                months.append(month)
                if len(months) >= 2:
                    return list(reversed(months[:2])) if same_months else months[:2]
    return months


def _pt_decimal(value: float) -> str:
    return f"{value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _semantic_text(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char)).replace(
        "m²", "m2"
    )


def _explicit_metric(query: str, tools: AgentTools) -> str | None:
    text = _semantic_text(query)
    measures = tools.analytics.semantic_layer()["measures"]
    matches: list[tuple[int, str]] = []
    for name, definition in measures.items():
        synonyms = [definition["label"], *definition.get("synonyms", [])]
        for synonym in synonyms:
            position = text.rfind(_semantic_text(str(synonym)))
            if position >= 0:
                matches.append((position, str(name)))
    return max(matches)[1] if matches else None


def _request_metric(request: AgentRequest, tools: AgentTools) -> str:
    if metric := _explicit_metric(request.query, tools):
        return metric
    for previous in reversed(_previous_user_queries(request)):
        if metric := _explicit_metric(previous, tools):
            return metric
    return "sales_per_sqm"


def _explicit_group_by(query: str, tools: AgentTools) -> str | None:
    text = _semantic_text(query)
    dimensions = tools.analytics.semantic_layer()["dimensions"]
    matches: list[tuple[int, str]] = []
    for name, definition in dimensions.items():
        candidates = [name, *definition.get("synonyms", [])]
        for candidate in candidates:
            normalized = _semantic_text(str(candidate))
            for prefix in ("por ", "cada "):
                position = text.rfind(prefix + normalized)
                if position >= 0:
                    matches.append((position, str(name)))
            if re.search(
                rf"\b(?:qual|que)\s+{re.escape(normalized)}\b.*"
                r"\b(?:mais|maior|menos|menor|lider)",
                text,
            ):
                matches.append((0, str(name)))
    if "mes a mes" in text:
        matches.append((text.rfind("mes a mes"), "month"))
    return max(matches)[1] if matches else None


def _filters(query: str, tools: AgentTools) -> dict[str, Any]:
    text = _semantic_text(query)
    arguments: dict[str, Any] = {}
    for store in tools.analytics.stores():
        if (
            _semantic_text(store["store_name"]) in text
            or _semantic_text(store["store_id"]) in text
        ):
            arguments["store_id"] = store["store_id"]
            break
    for month, number in MONTH_TO_NUMBER.items():
        if _semantic_text(month) in text:
            arguments["month_number"] = number
            break
    ontology = tools.analytics.semantic_layer()
    category = ontology["dimensions"]["category"]
    for key, member in category.get("members", {}).items():
        aliases = [key, member["label"], *member.get("aliases", [])]
        if any(_semantic_text(alias) in text for alias in aliases):
            arguments["store_category"] = key
            break
    rows = tools.analytics.history()
    for event_name in {str(row["event_name"]) for row in rows}:
        normalized_event = _semantic_text(event_name)
        distinctive_terms = [term for term in normalized_event.split() if len(term) >= 5]
        if normalized_event in text or any(term in text for term in distinctive_terms):
            arguments["event_name"] = event_name
            break
    return arguments


def _request_filters(request: AgentRequest, tools: AgentTools) -> dict[str, Any]:
    """Inherit omitted filters while giving the current question precedence."""
    resolved = _filters(request.query, tools)
    for previous in reversed(_previous_user_queries(request)):
        inherited = _filters(previous, tools)
        for key, value in inherited.items():
            resolved.setdefault(key, value)
        if {"store_id", "month_number"}.issubset(resolved):
            break
    return resolved


def _observed_prediction_inputs(
    request: AgentRequest, tools: AgentTools
) -> dict[str, Any]:
    """Use an observed store-month row as explicit premises for chat predictions."""
    filters = _request_filters(request, tools)
    store_id = filters.get("store_id")
    month_number = filters.get("month_number")
    if not store_id or not month_number:
        raise ClarificationNeeded(
            "A operação requer loja e mês; informe ambos para que eu recupere as "
            "premissas observadas de aluguel, fluxo e evento."
        )
    rows = tools.analytics.history(store_id=store_id, month_number=month_number)
    if len(rows) != 1:
        raise ValueError("Não encontrei uma observação única para essa loja e esse mês.")
    row = rows[0]
    return {
        "store_id": row["store_id"],
        "month_number": int(row["month_number"]),
        "rent_per_sqm": float(row["rent_per_sqm"]),
        "visitor_flow_thousands": float(row["visitor_flow_thousands"]),
        "event_name": row["event_name"],
    }


def _previous_user_queries(request: AgentRequest) -> list[str]:
    messages = [message.content for message in request.history if message.role == "user"]
    legacy = request.context.get("conversation", [])
    messages.extend(item for item in legacy if isinstance(item, str) and item.strip())
    return messages


def _provider_history(request: AgentRequest) -> list[dict[str, str]]:
    return [message.model_dump() for message in request.history]


def _percentage_change(query: str) -> float | None:
    normalized = query.casefold()
    match = re.search(r"([-+]?\d+(?:[.,]\d+)?)\s*%", normalized)
    value: float | None
    if match:
        value = float(match.group(1).replace(",", "."))
    else:
        words = {
            "cinco": 5.0,
            "dez": 10.0,
            "quinze": 15.0,
            "vinte": 20.0,
        }
        value = next(
            (number for word, number in words.items() if f"{word} por cento" in normalized),
            None,
        )
        if value is None:
            return None
    if any(term in normalized for term in ("queda", "cai", "caís", "cais", "menos", "redu")):
        return -abs(value)
    return value


def deterministic_route(request: AgentRequest, tools: AgentTools) -> tuple[str, dict[str, Any]]:
    intent = _route_intent(request, tools)
    query = request.query.casefold()
    group_by = _explicit_group_by(request.query, tools)
    if group_by and intent in {"historical", "compare_stores"} and group_by != "store":
        return "query_business_metrics", {
            "analysis": "dimension_breakdown",
            "metric": _request_metric(request, tools),
            "group_by": group_by,
            **_request_filters(request, tools),
        }
    if intent == "limitations":
        return "get_data_limitations", {}
    if intent == "eda":
        return "get_eda_summary", {}
    if intent == "pca":
        return "get_pca_analysis", {}
    if intent == "model":
        return "get_model_performance", {}
    if intent == "compare_stores":
        return "query_business_metrics", {
            "analysis": "store_ranking",
            "metric": _request_metric(request, tools),
        }
    if intent == "compare_periods":
        mentioned_months = _comparison_months(request)
        if len(mentioned_months) < 2:
            raise ClarificationNeeded("A comparação requer dois meses claramente identificados.")
        return "query_business_metrics", {
            "analysis": "period_comparison",
            "month_number": mentioned_months[0],
            "comparison_month_number": mentioned_months[1],
            "metric": _request_metric(request, tools),
        }
    if intent == "compare_scenarios":
        baseline = request.context.get("baseline")
        scenario_a = request.context.get("scenario_a")
        scenario_b = request.context.get("scenario_b")
        if not baseline or not scenario_a or not scenario_b:
            raise ClarificationNeeded(
                "A comparação requer os valores de baseline, cenário A e cenário B."
            )
        return "compare_scenarios", {
            "baseline": baseline,
            "scenario_a": scenario_a,
            "scenario_b": scenario_b,
        }
    if intent == "simulate":
        baseline = request.context.get("baseline")
        scenario = request.context.get("scenario")
        if not baseline:
            baseline = _observed_prediction_inputs(request, tools)
        if baseline and not scenario:
            change = _percentage_change(query)
            if change is not None:
                scenario = dict(baseline)
                scenario["visitor_flow_thousands"] = round(
                    scenario["visitor_flow_thousands"] * (1 + change / 100), 6
                )
        if not baseline or not scenario:
            raise ClarificationNeeded(
                "Preciso saber quanto o fluxo deve variar. Informe, por exemplo, "
                "um aumento ou uma queda de 10%."
            )
        return "simulate_scenario", {"baseline": baseline, "scenario": scenario}
    if intent == "explain_prediction":
        prediction = request.context.get("prediction") or _observed_prediction_inputs(
            request, tools
        )
        return "explain_prediction", prediction
    if intent == "predict":
        prediction = request.context.get("prediction") or _observed_prediction_inputs(
            request, tools
        )
        return "predict_sales", prediction
    filters = _request_filters(request, tools)
    if group_by:
        return "query_business_metrics", {
            "analysis": "dimension_breakdown",
            "metric": _request_metric(request, tools),
            "group_by": group_by,
            **filters,
        }
    semantic_query = _semantic_text(query)
    if any(term in semantic_query for term in ("aquela loja", "aquele mes", "dela")):
        missing = [
            label
            for key, label in (("store_id", "loja"), ("month_number", "mês"))
            if key not in filters
        ]
        if missing:
            raise ClarificationNeeded(
                "A referência anterior não está mais disponível. Repita "
                + " e ".join(missing)
                + " para eu consultar sem adivinhar."
            )
    return "query_business_metrics", {
        "analysis": "summary",
        "metric": _request_metric(request, tools),
        **filters,
    }


MONTH_NAMES = {
    1: "janeiro",
    2: "fevereiro",
    3: "março",
    4: "abril",
    5: "maio",
    6: "junho",
    7: "julho",
    8: "agosto",
    9: "setembro",
    10: "outubro",
    11: "novembro",
    12: "dezembro",
}


def _metric_value(metric: str, value: float) -> str:
    formatted = _pt_decimal(value)
    if metric in {"sales_per_sqm", "rent_per_sqm"}:
        return f"R$ {formatted}/m²"
    return f"{formatted} mil visitantes"


def _historical_answer(payload: dict[str, Any]) -> str:
    metric = payload["metric"]
    filters = payload["filters"]
    month = MONTH_NAMES.get(filters.get("month_number"))
    store_id = filters.get("store_id")
    store = store_id.removeprefix("store_").replace("_", " ").title() if store_id else None
    count = payload["count"]
    mean = _metric_value(metric, payload["mean"])

    if count == 1 and month and store:
        return f"Em {month}, a {store} registrou {mean}."

    metric_label = {
        "sales_per_sqm": "vendas por metro quadrado",
        "rent_per_sqm": "aluguel por metro quadrado",
        "visitor_flow_thousands": "fluxo de visitantes",
    }[metric]
    period = f"Em {month}" if month else "No período disponível"
    if store:
        subject = f"a {store}"
    elif month:
        subject = f"as {count} lojas"
    else:
        subject = f"os {count} registros"
    minimum = _metric_value(metric, payload["minimum"])
    maximum = _metric_value(metric, payload["maximum"])
    median = _metric_value(metric, payload["median"])
    return (
        f"{period}, {subject} apresentaram média de {mean} em {metric_label}. "
        f"Os valores ficaram entre {minimum} e {maximum}, com mediana de {median}."
    )


def _deterministic_answer(name: str, payload: dict[str, Any]) -> tuple[str, AnswerType]:
    if name == "query_business_metrics":
        analysis = payload["analysis"]
        if analysis == "summary":
            return _historical_answer(payload), "historical"
        if analysis == "store_ranking":
            first, last = payload["ranking"][0], payload["ranking"][-1]
            return (
                f"{first['store_name']} lidera com {_pt_decimal(first['value'])}; "
                f"{last['store_name']} tem {_pt_decimal(last['value'])} na mesma métrica.",
                "historical",
            )
        if analysis == "dimension_breakdown":
            groups = payload["groups"]
            if not groups:
                return "Não encontrei grupos para os filtros informados.", "historical"
            first, last = groups[0], groups[-1]
            first_value = _metric_value(payload["metric"], first["value"])
            last_value = _metric_value(payload["metric"], last["value"])
            return (
                f"{first['label']} apresenta a maior média, {first_value}; "
                f"{last['label']} registra {last_value}.",
                "historical",
            )
        return (
            f"A diferença entre os períodos é {_pt_decimal(payload['absolute_difference'])}, "
            f"ou {_pt_decimal(payload['percentage_difference'])}%.",
            "historical",
        )
    if name == "predict_sales":
        low, high = payload["prediction_interval"]
        return (
            f"A previsão é {_pt_decimal(payload['value'])} por metro quadrado, com intervalo "
            f"empírico entre {_pt_decimal(low)} e {_pt_decimal(high)}. "
            "As premissas do cenário foram mantidas explicitamente.",
            "predictive",
        )
    if name == "simulate_scenario":
        return (
            f"O cenário muda a previsão em {_pt_decimal(payload['absolute_difference'])}, "
            f"uma variação associativa de {_pt_decimal(payload['percentage_difference'])}%. "
            "Isso não representa efeito causal garantido.",
            "simulation",
        )
    if name == "compare_scenarios":
        return (
            "A diferença prevista entre os dois cenários é "
            f"{_pt_decimal(payload['difference_between_scenarios'])}. "
            "A comparação não representa efeito causal garantido.",
            "simulation",
        )
    if name == "explain_prediction":
        prediction = payload["prediction"]
        return (
            f"A previsão explicada é {_pt_decimal(prediction['value'])} por metro quadrado. "
            "As importâncias são globais e não causais.",
            "explanation",
        )
    if name == "get_model_performance":
        champion = payload["metadata"]
        row = next(
            item for item in payload["leaderboard"] if item["model"] == champion["model_name"]
        )
        model_name = champion["model_name"].replace("_", " ").title()
        mae = _pt_decimal(row["mae"])
        return (
            f"O melhor resultado foi do {model_name}, com MAE de R$ {mae}/m² na validação "
            f"publicada. Em termos práticos, suas previsões se desviaram em média R$ {mae}/m² "
            "dos valores observados.",
            "explanation",
        )
    if name == "get_pca_analysis":
        first = payload["explained_variance"][0]
        explained = 100 * first["explained_variance_ratio"]
        return (
            f"O primeiro componente explica {_pt_decimal(explained)}% da variância. "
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
        "estimar retorno garantido. Para avançar, seria necessário comparar grupos ou "
        "períodos equivalentes, controlar confundidores e medir custos e resultados.",
        "explanation",
    )


def build_agent_graph(
    tools: AgentTools,
    provider: LLMProvider | None = None,
    *,
    provider_routing: bool = False,
):
    async def scope_guard(state: AgentState) -> AgentState:
        conversational = _conversational_answer(state["request"].query)
        if conversational:
            return {**state, "answer": conversational, "answer_type": "explanation"}
        unsupported = unsupported_data_reason(state["request"].query)
        if unsupported:
            return {**state, "error": unsupported}
        request = state["request"]
        previous_in_scope = any(
            in_scope(previous) for previous in _previous_user_queries(request)
        )
        inherited_scope = previous_in_scope and (
            _is_follow_up(request.query)
            or bool(_filters(request.query, tools))
            or _percentage_change(request.query) is not None
            or len(request.query.split()) <= 4
        )
        if not in_scope(request.query) and not inherited_scope:
            return {
                **state,
                "error": (
                    "Meu foco é o desempenho do shopping. Posso ajudar com vendas por metro "
                    "quadrado, fluxo, aluguel, lojas, PCA, modelos, previsões e cenários."
                ),
            }
        return state

    async def route(state: AgentState) -> AgentState:
        try:
            if provider and provider_routing:
                name, arguments = await provider.select_tool(
                    _contextual_query(state["request"]),
                    list(tools.registry()),
                    _provider_history(state["request"]),
                )
            else:
                name, arguments = deterministic_route(state["request"], tools)
            return {**state, "tool_name": name, "arguments": arguments}
        except ClarificationNeeded as exc:
            return {**state, "error": str(exc), "error_type": "clarification"}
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
        answer_type: AnswerType
        if provider:
            try:
                answer = await provider.compose(
                    state["request"].query,
                    state["tool_name"],
                    state["payload"],
                    _provider_history(state["request"]),
                )
            except Exception:
                answer, _ = _deterministic_answer(state["tool_name"], state["payload"])
            _, answer_type = _deterministic_answer(state["tool_name"], state["payload"])
        else:
            answer, answer_type = _deterministic_answer(state["tool_name"], state["payload"])
        grounding_payload = {
            "arguments": state.get("arguments", {}),
            "result": state["payload"],
        }
        grounded, _ = validate_numeric_grounding(answer, grounding_payload)
        if not grounded or IMPLEMENTATION_JARGON.search(answer):
            answer, answer_type = _deterministic_answer(
                state["tool_name"], state["payload"]
            )
            grounded, unsupported = validate_numeric_grounding(answer, grounding_payload)
            if not grounded:
                return {
                    **state,
                    "error": f"Numeric grounding failed for values: {unsupported}",
                }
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
                answer_type=(
                    "clarification"
                    if state.get("error_type") == "clarification"
                    else "refusal"
                ),
                tool_calls=attempted,
                request_id=state["request_id"],
            )
            return {**state, "response": response}
        if "payload" not in state:
            response = AgentResponse(
                answer=state["answer"],
                answer_type=state["answer_type"],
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
        "scope_guard",
        lambda state: "finalize" if state.get("error") or state.get("answer") else "route",
    )
    graph.add_edge("route", "execute")
    graph.add_edge("execute", "compose")
    graph.add_edge("compose", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile()
