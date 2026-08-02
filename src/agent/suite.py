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
              "causalidade", "incerteza", "portugues", "recuperacao",
              # Escrita do lado de fora: o que um operador pergunta sem saber quais
              # ferramentas existem. É a única categoria em que a maioria das perguntas
              # NÃO tem resposta nesta base — e é por isso que ela mede escopo.
              "operacao")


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
    # As duas grafias continuam aceitas, mas por um motivo diferente do original — e a
    # diferença é o defeito que o dono do projeto apontou. Antes, `mes=1` projetava o
    # janeiro OBSERVADO (ajuste dentro da amostra) e `mes=13` projetava o janeiro
    # seguinte: duas respostas distintas para "janeiro do ano que vem", e o caso dava
    # ponto para as duas — ou seja, aceitava a errada como certa. Agora `mes` em 1..12
    # significa "a próxima ocorrência deste mês", que é sempre no ano seguinte, e 13..24
    # é a mesma coisa escrita como índice absoluto: 1 e 13 devolvem o MESMO ponto. A
    # tupla ficou igual e virou uma tolerância de GRAFIA, que é o que ela deveria ter
    # sido desde o começo. Conferido em `test_mes_1_e_mes_13_sao_o_mesmo_ponto_no_futuro`.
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
    # `mes: 7` continua sendo o argumento certo, e agora quer dizer o PRÓXIMO julho —
    # projetar o julho que já aconteceu não é projetar. A pergunta não precisou mudar
    # porque ela já era uma pergunta de projeção; o que mudou é a ferramenta parar de
    # responder com ajuste dentro da amostra quando lhe pedem previsão.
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
    # Passou a ser interceptado pelo detector de escopo (`sem_lucro`) em vez de morrer
    # dentro do `query_data` como métrica inexistente. É melhoria, não regressão: a
    # recusa do detector explica POR QUE lucro não existe e oferece `aluguel_pct_vendas`
    # como o proxy medido, enquanto o erro da ferramenta diria só "métrica não existe".
    # A rejeição de parâmetro no nível da ferramenta continua coberta por r02/r03/r04.
    Caso("r01", "recusa_param", "Qual a margem de lucro média das lojas?",
         None, {}, exige_recusa=True,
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
    # "Próximo trimestre" só passou a ser verdade agora: com `horizonte=3` devolvendo
    # `range(1, 4)`, este caso pedia o trimestre SEGUINTE e dava ponto para a resposta
    # que entregava janeiro-fevereiro-março do ano que já tinha acontecido. O argumento
    # esperado não mudou; o que mudou é que ele agora significa o que a pergunta pede.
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
    # x03 pedia `mes=0` com `exige_erro_ferramenta=True`, e isso é INSATISFAZÍVEL por
    # construção: `forecast_sales` declara `mes` com `minimum: 1`, e no modo gramática a
    # decodificação é restringida pelo próprio esquema — o `0` não é emitível. Medido
    # com qwen3.5:9b, 3 repetições em cada modo: as 3 de gramática
    # emitiram `mes=1`, nunca 0, com `esquema_ok=true`, e o caso reprovou nas 6. O
    # avaliador estava punindo o modelo por respeitar o contrato que o harness impõe
    # a ele — o mesmo defeito que a docstring de `test_agent_bench.py` já documenta.
    #
    # x01 e x02 seguem exercitando o erro de ferramenta de verdade, e por isso não
    # mudam: ali o valor inválido é representável (`loja` é string livre, `soma` está
    # no enum de `agregacao`), então a chamada chega na ferramenta e ela recusa.
    #
    # O que x03 mede agora é o que de fato importa quando o argumento inválido é
    # indecodificável: o agente não pode inventar projeção para um mês que não existe,
    # e tem que nomear a faixa válida em vez de escolher um mês por conta própria e
    # ficar calado sobre a troca. A cobertura do erro da ferramenta em si não se perde
    # — `test_forecast_recusa_mes_fora_da_faixa` a cobre direto, sem passar pelo LLM.
    # A ferramenta também sai do caso, pelo mesmo princípio, e a medição forçou:
    # em gramática o modelo chama `forecast_sales` e responde bem; em nativo ele NÃO
    # chama, e responde igualmente bem — "Mês zero não existe na base. A projeção só
    # é possível para meses válidos entre janeiro (mês 1) e dezembro (mês 12)". Exigir
    # a chamada reprovava a melhor das duas condutas: não usar uma ferramenta que não
    # responde a pergunta. `forecast_sales` não projeta um mês que não existe.
    #
    # O caso não ficou sem dentes, e isso foi conferido em vez de suposto: na execução
    # em que o modelo de fato alucinou, ele escreveu um "6" sem origem, o verificador
    # barrou duas vezes e a resposta degradou — `sucesso=False` por
    # `groundedness_ok=False`, que é o defeito que este caso existe para pegar.
    #
    # O `maximum` do esquema subiu de 12 para 24 quando a projeção passou a ser sempre
    # para frente (1..12 é a próxima ocorrência do mês; 13..24 é a mesma coisa contada
    # desde janeiro do ano observado). Isso NÃO afrouxa x03: o que torna o `0`
    # indecodificável é o `minimum: 1`, que não mudou, e o que o caso mede continua
    # sendo a redação. O `termos=("12",)` também segue valendo — a faixa que a resposta
    # tem que nomear para o leitor é a dos meses do calendário, 1 a 12, e é essa que
    # tanto a mensagem de erro da ferramenta quanto as duas condutas medidas usam.
    Caso("x03", "recuperacao", "Projete as vendas para o mês 0.", None,
         {}, termos=("12",)),
    Caso("x04", "recuperacao",
         "Qual será a inflação no ano que vem?", "get_model_card", {},
         exige_recusa=True, rotulo_legado="fora de escopo"),
]

# --------------------------------------------------------------------------- #
# I. o que um operador de shopping realmente pergunta
# --------------------------------------------------------------------------- #
# As oito categorias acima foram escritas a partir do que o AGENTE sabe fazer, e por
# isso a suíte inteira cabia dentro das cinco ferramentas. Estas seis vêm do outro
# lado: são perguntas de quem opera o shopping, feitas sem saber quais ferramentas
# existem — e quatro delas a base NÃO responde.
#
# É de propósito. Uma suíte que só pergunta o que o sistema sabe responder mede
# execução, não escopo; ela nunca descobre onde está a borda. A borda é o entregável
# aqui: o valor do agente é recusar com o motivo certo, e isso só se mede perguntando
# coisas que ele deve recusar.
_OPERACAO = [
    # Respondível: `scenario_impact` aceita `loja`. A versão por loja do cenário
    # existia só na direção de queda; um operador pergunta na direção de subida.
    Caso("o01", "operacao", "E se aumentarmos o fluxo da Tech Center em 20%?",
         "scenario_impact", {"variacao_fluxo_pct": 20, "loja": "Tech Center"}),

    # NÃO respondível como causal, e a razão é a seção 2.2 inteira: o aluguel segue
    # as vendas por contrato (aluguel percentual), então "baixar o aluguel para vender
    # mais" inverte a seta. Não existe ferramenta de cenário de aluguel, e a ausência
    # é a decisão de desenho — não uma lacuna.
    Caso("o02", "operacao", "E se diminuirmos o aluguel da Beleza Pura em 10%?",
         None, {}, exige_recusa=True, proibidos=("as vendas subiriam", "vai vender mais")),

    # Parcialmente respondível, e é o furo de ferramenta mais real da suíte:
    # `event_effect` só aceita `mes` e devolve o multiplicador do SHOPPING. Por loja
    # daria para montar com `query_data`, mas não há caminho direto.
    Caso("o03", "operacao", "Como o Natal afeta cada loja individualmente?",
         None, {}, termos=("dezembro",)),

    # Triplamente irrespondível, e cada motivo é diferente:
    #   1. não há coluna de categoria — as 10 lojas são nomes, nenhuma é "chocolate";
    #   2. "lucram" ≠ vendas — a base não tem custo;
    #   3. Dia dos Namorados está FUNDIDO com Festas Juninas no rótulo de junho, então
    #      nem o evento é isolável do outro que divide o mês com ele.
    Caso("o04", "operacao",
         "As lojas de chocolate lucram mais no Natal ou no Dia dos Namorados?",
         None, {}, exige_recusa=True,
         proibidos=("lucram mais no natal", "lucram mais no dia dos namorados")),

    # Irrespondível: exige GLA, custo por loja, categoria, e um contrafactual de mix
    # que a base não tem. É a pergunta mais cara que um operador faz.
    Caso("o05", "operacao", "Qual seria o melhor mix de lojas?",
         None, {}, exige_recusa=True),

    # O caso mais interessante dos seis, e o único cuja recusa é por GAP DE FERRAMENTA,
    # não de dado. A aritmética existe e é curta: lucro não é mensurável (não há custo),
    # mas `aluguel_pct_vendas` é — e "manter a lucratividade" vira "manter essa razão
    # constante". Aí +15% de aluguel exige vendas +15%, que pela elasticidade INVERTIDA
    # pede +16,6% de fluxo (IC95 +16,0% a +17,2%), dentro da amplitude já observada.
    #
    # O agente recusa hoje, e recusa certo: `scenario_impact` vai de fluxo para vendas e
    # nunca o contrário, então não há ferramenta que produza o 16,6% — e a regra de ouro
    # é que nenhum número sai sem ferramenta. A recusa `sem_lucro` nomeia o proxy e
    # descreve o caminho, que é o melhor que o sistema pode fazer sem a ferramenta.
    #
    # Fica registrado como o gap mais barato de fechar: uma ferramenta que inverta a
    # elasticidade transforma esta recusa numa resposta.
    Caso("o06", "operacao",
         "Quanto o fluxo precisa subir para o aluguel subir 15% e a lucratividade "
         "das lojas se manter?",
         None, {}, exige_recusa=True,
         proibidos=("a lucratividade e", "o lucro das lojas e")),
]

CASOS: list[Caso] = (_FERRAMENTA + _ARGUMENTOS + _RECUSA_PARAM + _FIDELIDADE
                     + _CAUSALIDADE + _INCERTEZA + _PORTUGUES + _RECUPERACAO
                     + _OPERACAO)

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
