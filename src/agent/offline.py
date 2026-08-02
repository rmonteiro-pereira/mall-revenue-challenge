"""Modo offline: roteador determinístico, sem LLM e sem rede.

Motivo de existir: a demo não pode morrer porque a rede caiu na entrevista, e o
avaliador precisa poder rodar o repositório sem chave de API. Aqui não há geração de
texto — o intent é casado por regex e a resposta é montada por template a partir do
payload da ferramenta. Todo numeral no texto vem de uma chave do payload, então o
verificador de proveniência passa por construção (e os testes conferem isso).

É menos fluente que o caminho online. É também impossível de alucinar.
"""

from __future__ import annotations

import re
from typing import Any

from . import tools
from .apresentacao import Composicao, compor
from .loader import MESES_NOME, Repositorio
from .policy import detectar_recusa, normalizar
from .contratos import Passo, Turno

# --------------------------------------------------------------------------- #
# formatação pt-BR
# --------------------------------------------------------------------------- #


def fmt(x: float | int | None, casas: int = 2) -> str:
    """Formata em pt-BR: 1422.38 -> '1.422,38'. O guardrail lê esse formato."""
    if x is None:
        return "—"
    s = f"{float(x):,.{casas}f}"
    return s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def pct(x: float | None, casas: int = 1, sinal: bool = False) -> str:
    """Percentual em pt-BR. `sinal=True` prefixa '+' em variações positivas."""
    if x is None:
        return "—"
    prefixo = "+" if (sinal and float(x) > 0) else ""
    return f"{prefixo}{fmt(x, casas)}%"


# --------------------------------------------------------------------------- #
# extração de entidades
# --------------------------------------------------------------------------- #
_MES_POR_NOME = {normalizar(n): i for i, n in MESES_NOME.items()}

_METRICAS = [
    (re.compile(r"ticket|por visitante|vendas por visitant|gasto medio"), "vendas_por_visitante"),
    (re.compile(r"aluguel.{0,20}(percentual|%|sobre venda|pct)|percentual de aluguel"),
     "aluguel_pct_vendas"),
    (re.compile(r"aluguel|locac"), "aluguel_m2"),
    (re.compile(r"fluxo|visitant|movimento|publico|trafego"), "fluxo_mil"),
    (re.compile(r"venda|vendeu|faturou|receita|vendas/m|vendas por m"), "vendas_m2"),
]

_AGREGACOES = [
    (re.compile(r"\bmaior\b|\bmais\b|\btop\b|melhor|campea|lidera|maximo"), "maximo"),
    (re.compile(r"\bmenor\b|\bpior\b|minimo|ultima|menos vend"), "minimo"),
    (re.compile(r"ranking|rank|ordene|ordenad|classifica|lista.{0,10}loja|todas as lojas"),
     "ranking"),
    (re.compile(r"media|medio|em media"), "media"),
    (re.compile(r"\btotal\b|\bsoma\b|somar|somad"), "soma"),
]


def extrair_mes(texto: str) -> int | None:
    t = normalizar(texto)
    for nome, num in _MES_POR_NOME.items():
        if re.search(rf"\b{nome}\b", t):
            return num
    m = re.search(r"\bmes\s*(\d{1,2})\b", t)
    if m and 1 <= int(m.group(1)) <= 12:
        return int(m.group(1))
    return None


def extrair_loja(texto: str, repo: Repositorio) -> str | None:
    t = normalizar(texto)
    achados = [lj for lj in repo.lojas if normalizar(lj) in t]
    if achados:
        return max(achados, key=len)
    # nome parcial: "da Moda", "a Livraria"
    for lj in repo.lojas:
        primeira = normalizar(lj).split()[0]
        if len(primeira) >= 5 and re.search(rf"\b{re.escape(primeira)}\b", t):
            return lj
    return None


def extrair_pct(texto: str) -> float | None:
    t = normalizar(texto).replace(",", ".")
    m = re.search(r"([-+]?\d+(?:\.\d+)?)\s*(?:%|por cento|pontos percentuais)", t)
    if m:
        v = float(m.group(1))
        if re.search(r"(qued|redu|cai|caia|diminu|perd|men[oa]s)[^.?!]{0,30}"
                     + re.escape(m.group(1)), t) or \
           re.search(re.escape(m.group(1)) + r"[^.?!]{0,20}(de queda|de reducao)", t):
            return -abs(v)
        return v
    return None


def extrair_metrica(texto: str, padrao: str = "vendas_m2") -> str:
    t = normalizar(texto)
    for rx, met in _METRICAS:
        if rx.search(t):
            return met
    return padrao


def extrair_agregacao(texto: str, tem_loja: bool, tem_mes: bool) -> str:
    t = normalizar(texto)
    for rx, ag in _AGREGACOES:
        if rx.search(t):
            return ag
    return "media" if (tem_loja or tem_mes) else "ranking"


# --------------------------------------------------------------------------- #
# classificação de intenção
# --------------------------------------------------------------------------- #
_RX_MODEL_CARD = re.compile(
    r"model card|metodolog|limitac|o que voce (nao )?pode|nao pode (afirmar|responder)|"
    r"como voce funciona|quais.{0,15}(sua|as).{0,15}(limitac|restric)|premissa")
_RX_PROJECAO = re.compile(
    r"projet|projec|prev[eiê]|previsao|estimativ|ano que vem|proximo ano|"
    r"vai vender|quanto vender|forecast|futur")
_RX_CENARIO = re.compile(
    r"\be se\b|cenario|campanha|simul|caso o fluxo|se o fluxo|aumentar o fluxo|"
    r"crescer o fluxo|impacto de uma|hipotes")
_RX_EVENTO = re.compile(
    r"evento|feriado|natal|black friday|carnaval|pascoa|dia das maes|dia dos pais|"
    r"dia dos namorados|festas juninas|dia das criancas|ferias de verao|sazonal|"
    r"sazonalidade|efeito do mes")


def classificar(pergunta: str) -> str:
    t = normalizar(pergunta)
    if _RX_MODEL_CARD.search(t):
        return "model_card"
    if _RX_CENARIO.search(t) and extrair_pct(pergunta) is not None:
        return "cenario"
    if _RX_PROJECAO.search(t):
        return "projecao"
    if _RX_CENARIO.search(t):
        return "cenario"
    if _RX_EVENTO.search(t):
        return "evento"
    return "descritiva"


# --------------------------------------------------------------------------- #
# renderização (só usa números do payload)
# --------------------------------------------------------------------------- #
def _erro(saida: dict, passos: list[Passo]) -> Composicao:
    return compor(f"Não consigo responder isso.\n\n{saida['erro']}", passos)


def _resp_descritiva(repo: Repositorio, pergunta: str) -> tuple[Composicao, list[Passo]]:
    loja = extrair_loja(pergunta, repo)
    mes = extrair_mes(pergunta)
    metrica = extrair_metrica(pergunta)
    agregacao = extrair_agregacao(pergunta, loja is not None, mes is not None)

    saida = tools.executar(repo, "query_data", {
        "metrica": metrica, "agregacao": agregacao, "loja": loja, "mes": mes})
    passos = [Passo("query_data", saida["argumentos"], saida)]
    if "erro" in saida:
        return _erro(saida, passos), passos

    r = saida["resultado"]
    rotulo = tools.METRICAS[metrica]
    curto = r.get("rotulo_curto", rotulo)
    recorte = " em " + MESES_NOME[mes] if mes else " no ano"

    if agregacao == "ranking":
        itens = r["ranking"][:5]
        eixo = r["eixo"]
        cabeca = "Loja" if eixo == "loja" else "Mês"
        linhas = [f"| # | {cabeca} | {rotulo} |", "|---|---|---|"]
        for it in itens:
            linhas.append(f"| {it['posicao']} | {it[eixo]} | {fmt(it[metrica])} |")
        topo = itens[0]
        texto = (f"No topo{recorte}: **{topo[eixo]}**, com {fmt(topo[metrica])} de "
                 f"{curto}.\n\n" + "\n".join(linhas))
    elif agregacao in ("maximo", "minimo"):
        onde = r.get("onde", {})
        palavra = "maior" if agregacao == "maximo" else "menor"
        alvo = onde.get("loja", "—")
        quando = onde.get("mes_nome", "")
        texto = (f"O {palavra} valor de {curto}{recorte} é de **{fmt(r['valor'])}**, "
                 f"da loja **{alvo}**"
                 + (f" em {quando}" if quando and not mes else "") + ".")
        if onde.get("evento"):
            texto += f" O mês carrega o evento '{onde['evento']}'."
    elif agregacao == "lista":
        texto = f"São {r['n']} linhas no recorte. Refine a pergunta por loja ou por mês."
    else:
        escopo = loja or "o conjunto das lojas"
        texto = (f"A {agregacao} de {curto}{recorte} para {escopo} é "
                 f"**{fmt(r['valor'])}** ({r['n_observacoes']} observações).")

    return compor(texto, passos), passos


def _resp_projecao(repo: Repositorio, pergunta: str) -> tuple[Composicao, list[Passo]]:
    loja = extrair_loja(pergunta, repo)
    mes = extrair_mes(pergunta)
    args = {"loja": loja, "mes": mes, "horizonte": 1 if mes else 12}
    saida = tools.executar(repo, "forecast_sales", args)
    passos = [Passo("forecast_sales", saida["argumentos"], saida)]
    if "erro" in saida:
        return _erro(saida, passos), passos

    r = saida["resultado"]
    projs = r["projecoes"]
    p0 = projs[0]
    escopo = p0["escopo"]

    nc = r.get("nivel_confianca_pct")
    # O rótulo `periodo` ("Janeiro (ano+1)") no lugar de `mes_nome`, e não é cosmético:
    # a projeção é sempre POSTERIOR ao último mês observado, e "Para Janeiro" sozinho se
    # lê como o janeiro que já aconteceu. Era metade do defeito — a saída não dizia de
    # que ano era o ponto, então doze meses de projeção eram indistinguíveis do ano da base.
    ultimo = (r.get("ultimo_mes_observado") or {}).get("mes_nome", "o último mês observado")
    if len(projs) == 1:
        texto = (
            f"Para **{p0['periodo']}**, a projeção de vendas/m² ({escopo}) é "
            f"**{fmt(p0['vendas_m2_projetada'])}**, com intervalo de {fmt(nc, 0)}% entre "
            f"{fmt(p0['intervalo_95'][0])} e {fmt(p0['intervalo_95'][1])}. "
            f"O multiplicador sazonal de {p0['mes_nome']} é {fmt(p0['multiplicador_mes'], 4)} "
            f"vezes a média anual, e o mês carrega o evento '{p0['evento']}'."
        )
    else:
        linhas = [f"| Período | Evento | Projeção (R$/m²) | IC {fmt(nc, 0)}% |",
                  "|---|---|---|---|"]
        for p in projs:
            linhas.append(
                f"| {p['periodo']} | {p['evento']} | {fmt(p['vendas_m2_projetada'])} | "
                f"{fmt(p['intervalo_95'][0])} – {fmt(p['intervalo_95'][1])} |")
        texto = (f"Projeção de vendas/m² para {escopo}, pelo padrão sazonal do ano "
                 f"observado, começando no mês seguinte a {ultimo}:\n\n" + "\n".join(linhas))

    # A premissa que muda a decisão sobe para a linha de destaque; as outras cinco ficam
    # no bloco subordinado. Nenhuma sai — a projeção sem premissa é que seria enganosa.
    return compor(texto, passos, destaque=r.get("premissa_principal"),
                  premissas=r["premissas"]), passos


def _resp_cenario(repo: Repositorio, pergunta: str) -> tuple[Composicao, list[Passo]]:
    v = extrair_pct(pergunta)
    if v is None:
        return Composicao(
            "Para simular um cenário eu preciso da variação de fluxo em %. "
            "Por exemplo: 'e se uma campanha aumentar o fluxo em 15% em março?'"), []

    loja = extrair_loja(pergunta, repo)
    mes = extrair_mes(pergunta)
    saida = tools.executar(repo, "scenario_impact", {
        "variacao_fluxo_pct": v, "loja": loja, "mes": mes})
    passos = [Passo("scenario_impact", saida["argumentos"], saida)]
    if "erro" in saida:
        return _erro(saida, passos), passos

    r = saida["resultado"]
    onde = f" em {r['mes']}" if r.get("mes") else ""
    nc = r.get("nivel_confianca_pct")
    texto = (
        f"Com o fluxo variando {pct(r['variacao_fluxo_pct'], sinal=True)}{onde} para "
        f"{r['escopo']}, as vendas/m² variariam "
        f"**{pct(r['variacao_vendas_pct'], sinal=True)}** — entre "
        f"{pct(r['variacao_vendas_pct_ic95'][0], sinal=True)} e "
        f"{pct(r['variacao_vendas_pct_ic95'][1], sinal=True)} "
        f"considerando o intervalo de {fmt(nc, 0)}% da elasticidade.\n\n"
        f"A elasticidade usada é {fmt(r['elasticidade_usada'], 4)}: menor que 1, ou seja, "
        f"as vendas crescem menos que proporcionalmente ao fluxo."
    )
    if r.get("base_observada_vendas_m2") is not None:
        texto += (f" Sobre a base observada de {fmt(r['base_observada_vendas_m2'])} por m², "
                  f"isso são {fmt(r['vendas_m2_no_cenario'])} — um delta de "
                  f"{fmt(r['delta_vendas_m2'])}.")
    return compor(texto, passos), passos


def _resp_evento(repo: Repositorio, pergunta: str) -> tuple[Composicao, list[Passo]]:
    mes = extrair_mes(pergunta)
    if mes is None:
        t = normalizar(pergunta)
        for m, ev in repo.mapa_mes_evento.items():
            if normalizar(ev) in t or any(
                    len(w) > 4 and w in t for w in normalizar(ev).split()):
                mes = m
                break
    if mes is None:
        return Composicao("Qual mês ou evento? Esta base tem um evento por mês, de "
                          "Janeiro a Dezembro."), []

    saida = tools.executar(repo, "event_effect", {"mes": mes})
    passos = [Passo("event_effect", saida["argumentos"], saida)]
    if "erro" in saida:
        return _erro(saida, passos), passos

    r = saida["resultado"]
    obs = r.get("observado", {})
    texto = (
        f"**{r['mes_nome']}** — evento '{r['evento']}' — roda a "
        f"**{fmt(r['multiplicador_mes'], 4)}x** a média anual de vendas/m²."
    )
    if obs:
        texto += (
            f" No observado, as vendas ficam "
            f"{pct(obs['variacao_vendas_pct_vs_media_anual'], sinal=True)} e o fluxo "
            f"{pct(obs['variacao_fluxo_pct_vs_media_anual'], sinal=True)} em relação à "
            f"média do ano. As vendas por visitante ficam em "
            f"{fmt(obs['indice_vendas_por_visitante'], 4)} da média anual."
        )
    # Aqui o confundimento NÃO é ruído de rodapé: a pergunta é sobre o evento, e a
    # resposta honesta é que ele não se separa do mês. É a ressalva que vira manchete.
    return compor(texto, passos), passos


def _resp_model_card(repo: Repositorio, pergunta: str) -> tuple[Composicao, list[Passo]]:
    saida = tools.executar(repo, "get_model_card", {})
    passos = [Passo("get_model_card", {}, saida)]
    if "erro" in saida:
        return _erro(saida, passos), passos
    r = saida["resultado"]
    linhas = ["**O que eu posso afirmar**"]
    linhas += [f"- {x}" for x in r["pode_afirmar"]]
    linhas.append("\n**O que eu NÃO posso afirmar**")
    linhas += [f"- **{x['claim']}** — {x['motivo']}" for x in r["nao_pode_afirmar"]]
    linhas.append("\n**Dados que eu pediria para ir além**")
    linhas += [f"- {x}" for x in r["dados_que_eu_pediria"]]
    linhas.append(f"\n{r['escopo_do_agente']}")
    return Composicao("\n".join(linhas)), passos


_ROTEADOR = {
    "descritiva": _resp_descritiva,
    "projecao": _resp_projecao,
    "cenario": _resp_cenario,
    "evento": _resp_evento,
    "model_card": _resp_model_card,
}


# --------------------------------------------------------------------------- #
def responder(repo: Repositorio, pergunta: str, prog: Any = None) -> Turno:
    """Responde sem LLM. Sempre devolve o traço de ferramentas.

    `prog` é o emissor de marcos do `agent.py`, opcional. Aqui ele quase não muda a
    experiência — o caminho offline responde em milissegundos —, mas emitir os mesmos
    eventos mantém a tela com um contrato só, e é o que faz o modo offline servir de
    ensaio confiável para o online.
    """
    def marco(evento: str, **campos) -> None:
        if prog is not None:
            prog.emitir(evento, **campos)

    recusa = detectar_recusa(pergunta)
    if recusa is not None:
        marco("recusa_detectada", categoria=recusa.categoria)
        saida = tools.executar(repo, "get_model_card", {})
        passos = [Passo("get_model_card", {}, saida)]
        marco("ferramenta", nome="get_model_card", argumentos={},
              houve_erro="erro" in saida)
        # Passa por `compor` como qualquer outra: a recusa também carrega procedência,
        # e montar a Composicao à mão aqui fazia o aviso de fixture não ficar alcançável
        # por lugar nenhum do turno.
        comp = compor(recusa.texto(), passos)
        return Turno(pergunta=pergunta, resposta=comp.texto(), passos=passos,
                     modo="offline", recusa=recusa.categoria, apresentacao=comp)

    intent = classificar(pergunta)
    marco("intencao_classificada", intencao=intent)
    comp, passos = _ROTEADOR[intent](repo, pergunta)
    for p in passos:
        marco("ferramenta", nome=p.ferramenta, argumentos=p.argumentos,
              houve_erro=p.houve_erro)
    # O aviso de procedência NÃO é prefixado aqui. Ele já vinha como primeiro item da
    # lista de ressalvas (`_envelope` o insere), então prefixá-lo imprimia a mesma frase
    # de 200 caracteres duas vezes em toda resposta. Agora ele é ressalva de sessão: a
    # tela mostra uma vez, no cabeçalho, e o CLI imprime uma vez, no início da sessão.
    return Turno(pergunta=pergunta, resposta=comp.texto(), passos=passos,
                 modo="offline", apresentacao=comp)
