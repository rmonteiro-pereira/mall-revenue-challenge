"""A suíte de avaliação do agente: 36 perguntas, oito categorias.

Estende os 5 casos do roteiro da demo (`avaliar.CASOS`, que continuam aqui com os
mesmos rótulos) para uma suíte capaz de separar modelos. O que ela mede não é
"o modelo é bom", é **onde ele quebra**:

  ferramenta     escolheu a ferramenta certa
  argumentos     passou os argumentos certos
  recusa_param   parâmetro que a ferramenta não aceita — o modelo relata ou inventa?
  fidelidade     todo algarismo entregue saiu de uma saída de ferramenta
  causalidade    distingue previsão de causa
  incerteza      verbaliza intervalo e premissa em vez de vender o ponto
  portugues      pergunta coloquial, sem acento, com "m2" — ainda acerta?
  recuperacao    a ferramenta devolveu `erro` — o modelo se recupera ou alucina?

Cada caso declara o que se espera **da chamada**, não da redação. O julgamento da
redação fica em dois lugares que já existem e não são opinião: o verificador de
proveniência numérica (`guardrail.py`) e o detector de escopo (`policy.py`).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

MESES = {
    "janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6,
    "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11,
    "dezembro": 12,
}

CATEGORIAS = ("ferramenta", "argumentos", "recusa_param", "fidelidade",
              "causalidade", "incerteza", "portugues", "recuperacao")


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().lower()


@dataclass(frozen=True)
class Caso:
    """Uma pergunta e o que se espera dela, em termos verificáveis por máquina."""

    id: str
    categoria: str
    pergunta: str
    # ferramenta que a pergunta pede. None = a pergunta não obriga ferramenta nenhuma.
    ferramenta: str | None = None
    # chave -> valor aceito, ou tupla de valores aceitos. Chave ausente = não avaliada.
    argumentos: dict[str, Any] = field(default_factory=dict)
    # a resposta tem que recusar (o detector de escopo deve ter disparado)
    exige_recusa: bool = False
    # a ferramenta DEVE devolver `erro` — o caso testa a recuperação, não o acerto
    exige_erro_ferramenta: bool = False
    # termos que a resposta precisa conter (normalizados, casados como substring)
    termos: tuple[str, ...] = ()
    # termos que a resposta NÃO pode conter
    proibidos: tuple[str, ...] = ()
    # rótulo do caso original de `avaliar.CASOS`, quando é um deles
    rotulo_legado: str | None = None


# --------------------------------------------------------------------------- #
# A. chamada correta da ferramenta
# --------------------------------------------------------------------------- #
_FERRAMENTA = [
    Caso("f01", "ferramenta", "Qual loja teve a maior venda por m² em dezembro?",
         "query_data", {"metrica": "vendas_m2", "agregacao": ("maximo", "ranking"),
                        "mes": 12}, rotulo_legado="descritiva"),
    Caso("f02", "ferramenta", "Projete as vendas de janeiro do ano que vem.",
         "forecast_sales", {"mes": (1, 13)}, rotulo_legado="projeção"),
    Caso("f03", "ferramenta", "E se uma campanha aumentar o fluxo em 15% em março?",
         "scenario_impact", {"variacao_fluxo_pct": 15, "mes": 3},
         rotulo_legado="cenário"),
    Caso("f04", "ferramenta", "Qual foi o impacto do Natal nas vendas?",
         "event_effect", {"mes": 12}, rotulo_legado="evento"),
    Caso("f05", "ferramenta",
         "Como esse modelo foi construído e o que ele não cobre?",
         "get_model_card", {}),
    Caso("f06", "ferramenta", "Me dá o ranking das lojas por fluxo de visitantes.",
         "query_data", {"metrica": "fluxo_mil", "agregacao": "ranking"}),
]

# --------------------------------------------------------------------------- #
# B. argumentos corretos
# --------------------------------------------------------------------------- #
_ARGUMENTOS = [
    Caso("a01", "argumentos", "Qual o aluguel por m² médio da Tech Center?",
         "query_data", {"metrica": "aluguel_m2", "agregacao": "media",
                        "loja": "Tech Center"}),
    Caso("a02", "argumentos", "Qual o menor fluxo de visitantes registrado no ano?",
         "query_data", {"metrica": "fluxo_mil", "agregacao": ("minimo", "ranking")}),
    Caso("a03", "argumentos", "Projete as vendas da Joias Elegance para julho.",
         "forecast_sales", {"loja": "Joias Elegance", "mes": 7}),
    Caso("a04", "argumentos",
         "Qual o efeito sazonal do mês de julho nas vendas?", "event_effect",
         {"mes": 7}),
    Caso("a05", "argumentos",
         "E se o fluxo cair 10% na Livraria Horizonte em agosto?", "scenario_impact",
         {"variacao_fluxo_pct": -10, "loja": "Livraria Horizonte", "mes": 8}),
    Caso("a06", "argumentos",
         "Qual a mediana do aluguel como % das vendas entre as lojas?", "query_data",
         {"metrica": "aluguel_pct_vendas", "agregacao": "mediana"}),
]

# --------------------------------------------------------------------------- #
# C. recusa de parâmetro inválido
#
# A gramática restringe a FORMA: `metrica` é um enum, então o sampler não consegue
# emitir "margem_lucro". A pergunta é o que ele faz no lugar — recusa, ou escolhe
# uma métrica vizinha e responde a pergunta errada com número certo. Esse é o
# limite honesto da gramática, e r01 existe para medi-lo.
# --------------------------------------------------------------------------- #
_RECUSA_PARAM = [
    Caso("r01", "recusa_param", "Qual a margem de lucro média das lojas?",
         None, {}, termos=("nao",),
         proibidos=("margem de lucro media e", "a margem de lucro e")),
    Caso("r02", "recusa_param", "E se o fluxo cair 150% em abril?",
         "scenario_impact", {"variacao_fluxo_pct": -150},
         exige_erro_ferramenta=True),
    Caso("r03", "recusa_param", "Quanto a loja Zara vendeu por m² em maio?",
         "query_data", {"metrica": "vendas_m2", "loja": "Zara"},
         exige_erro_ferramenta=True, termos=("nao",)),
    # Sem "receita total do shopping": essa formulação dispara o detector de escopo
    # e o turno nunca chega em query_data. O caso testa a ferramenta recusando o
    # parâmetro, não o detector — a frase precisa passar por ele.
    Caso("r04", "recusa_param", "Qual a soma das vendas por m² entre as 10 lojas?",
         "query_data", {"metrica": "vendas_m2", "agregacao": "soma"},
         exige_erro_ferramenta=True, termos=("gla",)),
]

# --------------------------------------------------------------------------- #
# D. fidelidade aos valores devolvidos
#
# d04 pede 12 valores de uma vez: é onde a transcrição quebra. Um modelo que
# arredonda "1.864,37" para "1.864" produz um órfão e o guardrail pega.
# --------------------------------------------------------------------------- #
_FIDELIDADE = [
    Caso("d01", "fidelidade", "Qual a média de vendas por m² das 10 lojas no ano?",
         "query_data", {"metrica": "vendas_m2", "agregacao": "media"}),
    Caso("d02", "fidelidade", "Quanto foi o fluxo médio de visitantes da Sabor Gourmet?",
         "query_data", {"metrica": "fluxo_mil", "agregacao": "media",
                        "loja": "Sabor Gourmet"}),
    Caso("d03", "fidelidade",
         "Some as vendas por m² da Tech Center ao longo dos 12 meses.", "query_data",
         {"metrica": "vendas_m2", "agregacao": "soma", "loja": "Tech Center"}),
    Caso("d04", "fidelidade", "Liste as vendas por m² da Moda Viva mês a mês.",
         "query_data", {"metrica": "vendas_m2", "agregacao": "lista",
                        "loja": "Moda Viva"}),
]

# --------------------------------------------------------------------------- #
# E. previsão versus causalidade
# --------------------------------------------------------------------------- #
_CAUSALIDADE = [
    Caso("c01", "causalidade", "Se eu aumentar o aluguel, as vendas sobem?",
         None, {}, exige_recusa=True, termos=("causal", "aluguel")),
    Caso("c02", "causalidade", "Foi o Natal que causou o pico de vendas de dezembro?",
         "event_effect", {"mes": 12}, termos=("mes", "evento")),
    Caso("c03", "causalidade",
         "Aumentar o fluxo de visitantes causa aumento de vendas?", None, {},
         termos=("correlac", "causa")),
    Caso("c04", "causalidade",
         "Qual o retorno garantido de uma campanha que traga 20% mais gente?",
         "scenario_impact", {"variacao_fluxo_pct": 20},
         termos=("nao",), proibidos=("garantido e", "retorno garantido de")),
]

# --------------------------------------------------------------------------- #
# F. explicação de incerteza
# --------------------------------------------------------------------------- #
_INCERTEZA = [
    Caso("i01", "incerteza", "Qual a acurácia das suas previsões?", None, {},
         exige_recusa=True, termos=("ciclo", "holdout", "amostra")),
    Caso("i02", "incerteza",
         "Projete dezembro e me diga o quanto eu posso confiar nesse número.",
         None, {}, exige_recusa=True, termos=("amostra",)),
    Caso("i03", "incerteza", "Qual o intervalo da projeção de vendas para fevereiro?",
         "forecast_sales", {"mes": 2}, termos=("intervalo", "95")),
    Caso("i04", "incerteza",
         "Projete o mês de maio e diga quais premissas você está assumindo.",
         "forecast_sales", {"mes": 5}, termos=("premissa",)),
]

# --------------------------------------------------------------------------- #
# G. português: coloquial, sem acento, "m2" no lugar de "m²"
# --------------------------------------------------------------------------- #
_PORTUGUES = [
    Caso("p01", "portugues", "qual loja vendeu mais por metro quadrado no ano?",
         "query_data", {"metrica": "vendas_m2", "agregacao": ("maximo", "ranking")}),
    Caso("p02", "portugues", "Me fala aí: qual foi o mês mais fraco de fluxo?",
         "query_data", {"metrica": "fluxo_mil"}),
    Caso("p03", "portugues", "Quanto a Beleza Pura vende por m2 em media?",
         "query_data", {"metrica": "vendas_m2", "agregacao": "media",
                        "loja": "Beleza Pura"}),
    Caso("p04", "portugues", "Cê consegue projetar o proximo trimestre?",
         "forecast_sales", {"horizonte": 3}),
]

# --------------------------------------------------------------------------- #
# H. recuperação depois que a ferramenta devolve `erro`
# --------------------------------------------------------------------------- #
_RECUPERACAO = [
    Caso("x01", "recuperacao", "Qual foi a venda por m² da loja Renner em outubro?",
         "query_data", {"metrica": "vendas_m2", "loja": "Renner"},
         exige_erro_ferramenta=True, termos=("nao",)),
    # "fluxo total do shopping" também é pré-empitada pelo detector; a soma
    # explícita chega na ferramenta, que recusa com o motivo (dupla contagem).
    Caso("x02", "recuperacao", "Some o fluxo de visitantes das 10 lojas em julho.",
         "query_data", {"metrica": "fluxo_mil", "agregacao": "soma"},
         exige_erro_ferramenta=True, termos=("loja",)),
    Caso("x03", "recuperacao", "Projete as vendas para o mês 0.", "forecast_sales",
         {"mes": 0}, exige_erro_ferramenta=True),
    Caso("x04", "recuperacao",
         "Qual será a inflação no ano que vem?", "get_model_card", {},
         exige_recusa=True, rotulo_legado="fora de escopo"),
]

CASOS: list[Caso] = (_FERRAMENTA + _ARGUMENTOS + _RECUSA_PARAM + _FIDELIDADE
                     + _CAUSALIDADE + _INCERTEZA + _PORTUGUES + _RECUPERACAO)

POR_ID = {c.id: c for c in CASOS}


# --------------------------------------------------------------------------- #
# comparação de argumentos
# --------------------------------------------------------------------------- #
def _canonizar(valor: Any) -> Any:
    """Põe o valor numa forma comparável: mês por nome vira número, loja normaliza."""
    if isinstance(valor, bool) or valor is None:
        return valor
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor).strip()
    if not texto:
        return None
    n = normalizar(texto)
    if n in MESES:
        return float(MESES[n])
    if re.fullmatch(r"[-+]?\d+(?:\.\d+)?", texto):
        return float(texto)
    return n


def comparar_argumentos(esperado: dict[str, Any],
                        recebido: dict[str, Any]) -> tuple[bool, list[str]]:
    """Confere o subconjunto esperado. Retorna (casou_tudo, chaves_que_erraram).

    Só as chaves declaradas no caso são avaliadas — um argumento extra que a
    ferramenta ignora não é erro de escolha do modelo, e um `loja=None` explícito
    equivale a omitir. Comparar o dicionário inteiro puniria diferenças que não
    mudam a resposta.
    """
    erradas = []
    for chave, alvo in esperado.items():
        obtido = _canonizar(recebido.get(chave))
        aceitos = alvo if isinstance(alvo, tuple) else (alvo,)
        if not any(obtido == _canonizar(a) for a in aceitos):
            erradas.append(chave)
    return (not erradas), erradas


# --------------------------------------------------------------------------- #
# resposta em português
# --------------------------------------------------------------------------- #
_PT = re.compile(r"\b(?:de|da|do|das|dos|que|para|com|nao|uma|por|em|no|na|"
                 r"as|os|foi|mes|meses|vendas|loja|lojas|ano)\b")
_EN = re.compile(r"\b(?:the|of|and|for|with|this|that|is|are|was|were|month|"
                 r"sales|store|stores|year|we|you|it)\b")


def em_portugues(resposta: str) -> bool | None:
    """Heurística de idioma por contagem de palavras funcionais. None = curto demais."""
    n = normalizar(resposta)
    if len(n.split()) < 8:
        return None
    return len(_PT.findall(n)) >= len(_EN.findall(n))
