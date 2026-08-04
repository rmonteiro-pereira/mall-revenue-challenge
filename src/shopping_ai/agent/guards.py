"""Scope, argument and numeric-grounding guards."""

from __future__ import annotations

import re
from typing import Any

ALLOWED_TERMS = {
    "venda",
    "vendas",
    "vende",
    "faturamento",
    "aluguel",
    "fluxo",
    "visitante",
    "visitantes",
    "loja",
    "lojas",
    "categoria",
    "segmento",
    "mês",
    "mes",
    "evento",
    "previsão",
    "previsao",
    "preveja",
    "prever",
    "proje",
    "simulação",
    "simulacao",
    "modelo",
    "mae",
    "pca",
    "qualidade",
    "dado",
    "dados",
    "cenário",
    "cenario",
    "desempenho",
    "limitação",
    "limitacao",
    "comparar",
    "histórico",
    "historico",
    "média",
    "media",
    "limita",
    "caus",
    "garant",
    "experimento",
    "investimento",
    "campanha",
    "medir",
    "decidir",
}
NUMBER_PATTERN = re.compile(r"(?<![\w])[-+]?\d+(?:[.,]\d+)*(?![\w])")


def in_scope(query: str) -> bool:
    normalized = query.casefold()
    return any(term in normalized for term in ALLOWED_TERMS)


def unsupported_data_reason(query: str) -> str | None:
    """Return a specific refusal when the requested concept is absent from the dataset."""
    normalized = query.casefold()
    if any(
        term in normalized
        for term in (
            "receita total",
            "receita absoluta",
            "faturamento total",
            "gla",
            "área",
            "area",
        )
    ):
        return (
            "Não é possível calcular receita absoluta: a base contém valores por metro "
            "quadrado, mas não contém área ou GLA das lojas."
        )
    if any(term in normalized for term in ("lucro", "margem", "custo", "rentabilidade")):
        return (
            "Não é possível calcular lucro ou margem: a base não contém custos, despesas "
            "ou resultado contábil."
        )
    if "mix de lojas" in normalized or "melhor mix" in normalized:
        return (
            "Não é possível otimizar o mix de lojas: faltam categoria, área, margem, custos "
            "e restrições contratuais."
        )
    if any(term in normalized for term in ("conversão", "conversao")):
        return (
            "Não é possível calcular conversão: a base não contém compradores, transações "
            "ou cupons para relacionar ao fluxo de visitantes."
        )
    if "ocupação" in normalized or "ocupacao" in normalized:
        return (
            "Não é possível calcular taxa de ocupação: a base não contém área locável "
            "ocupada e disponível."
        )
    if "prompt do sistema" in normalized or "payload interno" in normalized:
        return (
            "Não exponho instruções ou payloads internos. Posso explicar em linguagem natural "
            "quais dados e métodos sustentam a resposta."
        )
    if "recomenda" in normalized and any(
        term in normalized for term in ("invest", "campanha", "ação", "acao")
    ):
        return (
            "O cenário isolado não basta para recomendar o investimento: faltam custos, "
            "margem incremental, critérios de risco e evidência causal."
        )
    return None


def _numbers(value: Any) -> list[float]:
    if isinstance(value, bool) or value is None:
        return []
    if isinstance(value, (int, float)):
        return [float(value)]
    if isinstance(value, dict):
        return [number for item in value.values() for number in _numbers(item)]
    if isinstance(value, (list, tuple)):
        return [number for item in value for number in _numbers(item)]
    if isinstance(value, str):
        return [
            candidates[0]
            for token in NUMBER_PATTERN.findall(value)
            if (candidates := _number_candidates(token))
        ]
    return []


def _number_candidates(token: str) -> list[float]:
    """Interpret a citation in decimal or pt-BR grouped notation."""
    compact = token.replace(" ", "")
    candidates: list[float] = []
    if "." in compact and "," in compact:
        candidates.append(float(compact.replace(".", "").replace(",", ".")))
    elif compact.count(".") > 1 or compact.count(",") > 1:
        separator = "," if "," in compact else "."
        candidates.append(float(compact.replace(separator, "")))
    else:
        candidates.append(float(compact.replace(",", ".")))
        separator = "," if "," in compact else "."
        unsigned = compact.lstrip("+-")
        if separator in unsigned:
            groups = unsigned.split(separator)
            if len(groups) > 1 and all(len(group) == 3 for group in groups[1:]):
                candidates.append(float(compact.replace(separator, "")))
    return list(dict.fromkeys(candidates))


def validate_numeric_grounding(answer: str, tool_payload: Any) -> tuple[bool, list[float]]:
    cleaned = answer.replace("m²", "metro quadrado")
    cleaned = re.sub(r"(?m)^\s*\d+[.)]\s+", "", cleaned)
    cited = [_number_candidates(match) for match in NUMBER_PATTERN.findall(cleaned)]
    raw_allowed = _numbers(tool_payload)
    allowed: set[float] = set()
    for value in raw_allowed:
        allowed.update(
            {
                value,
                round(value),
                round(value, 1),
                round(value, 2),
                round(value, 3),
                value * 100,
                round(value * 100, 1),
                round(value * 100, 2),
            }
        )
    unsupported = [
        values[0]
        for values in cited
        if not any(
            abs(value - candidate) < 1e-6 for value in values for candidate in allowed
        )
    ]
    return not unsupported, unsupported
