"""As cinco ferramentas determinísticas do agente.

Mundo fechado: nenhuma gera ou executa código. Entrada e saída são JSON.

Regra de ouro: **a ressalva viaja dentro do payload**. Não se confia em o modelo
lembrar do prompt de sistema — se um número não pode ser afirmado sozinho, a
ferramenta que o devolve entrega a ressalva colada nele.
"""

from __future__ import annotations

import math
from typing import Any, Callable

import numpy as np
import pandas as pd

from .loader import Repositorio

METRICAS = {
    "vendas_m2": "Vendas por m² (R$)",
    "aluguel_m2": "Aluguel por m² (R$)",
    "fluxo_mil": "Fluxo de visitantes (mil), por loja",
    "vendas_por_visitante": "Vendas por m² dividido por fluxo (proxy de ticket)",
    "aluguel_pct_vendas": "Aluguel como % das vendas",
}

# Rótulo para uso no meio de frase (o rótulo longo em minúsculas fica feio: "r$").
METRICAS_CURTAS = {
    "vendas_m2": "vendas por m²",
    "aluguel_m2": "aluguel por m²",
    "fluxo_mil": "fluxo de visitantes (mil)",
    "vendas_por_visitante": "vendas por visitante",
    "aluguel_pct_vendas": "aluguel como % das vendas",
}

NIVEL_CONFIANCA_PCT = 95
AGREGACOES = ["media", "mediana", "soma", "maximo", "minimo", "ranking", "lista"]

# A premissa que vale para a base inteira, e não para uma resposta em particular.
# Dita UMA vez, no cabeçalho da sessão; repetida a cada turno ela afoga o número que
# a pessoa perguntou — foi o achado mais grave da segunda rodada de uso.
PREMISSA_MES_EVENTO = (
    "Mês e evento são inseparáveis nesta base: são 12 eventos para 12 meses, um por "
    "mês. Todo efeito mensal é 'mês COM evento' — nenhum evento é separável do seu mês."
)

# Até quantas vezes a maior amplitude de fluxo observada dentro de uma loja o cenário
# aceita extrapolar. Dentro disso o resultado sai com a ressalva de EXTRAPOLAÇÃO; além
# disso `scenario_impact` recusa, porque deixa de ser extrapolação e vira aritmética sobre
# uma elasticidade que nada sustenta naquela faixa. 5x é generoso de propósito — o que se
# quer barrar é `variacao de fluxo 100000`, não um "e se dobrar?" ambicioso.
LIMITE_EXTRAPOLACAO = 5


# Ressalvas endereçadas ao MODELO, não ao leitor. **Lista fechada, e o fechamento é a
# peça de segurança.**
#
# Das três classificações, esta é a única que tira texto da tela sem pôr em outro lugar:
# `de_sessao` move para o cabeçalho, `resposta` fica junto do número, e `de_instrucao`
# some. Enquanto ela foi aberta, reclassificar uma ressalva de conteúdo como instrução a
# apagava da entrega inteira — e o teste que existia para impedir isso passava, porque ele
# perguntava ao próprio payload se aquilo era instrução. Tautologia: a declaração que
# removia era a mesma que autorizava a remoção.
#
# Uma revisão adversarial provou o furo três vezes, sempre com a suíte verde: a ressalva
# "o multiplicador vem de UMA observação por mês, não há erro-padrão temporal" sumia de
# toda superfície visível. Agora acrescentar instrução exige editar esta constante, que é
# um ato visível em diff — e `_envelope` recusa qualquer string que não esteja aqui.
RESSALVAS_DE_INSTRUCAO = frozenset({
    "OBRIGATÓRIO verbalizar as premissas: uma projeção sem elas é enganosa.",
})


# Somar métricas por m² entre lojas não dá receita: falta a área (GLA) de cada loja.
# Somar fluxo entre lojas conta a mesma pessoa várias vezes.
_SEM_SOMA = {
    "vendas_m2": (
        "Vendas/m² não se soma entre lojas: é uma métrica por área. Sem a GLA (área "
        "locável) de cada loja não dá para converter em receita do shopping — a soma "
        "de 10 valores por m² não é um valor em reais. A GLA por loja está na lista de "
        "dados que eu pediria."
    ),
    "aluguel_m2": (
        "Aluguel/m² não se soma entre lojas pelo mesmo motivo que vendas/m²: falta a GLA."
    ),
    "fluxo_mil": (
        "Somar o fluxo das 10 lojas NÃO dá o número de visitantes do shopping: "
        "'Fluxo de Visitantes (mil)' é por loja, e a mesma pessoa entra em várias lojas. "
        "A soma conta a mesma pessoa várias vezes. Para fluxo do shopping seria preciso "
        "a contagem de entrada nas portas, que não está na base."
    ),
    "vendas_por_visitante": "É uma razão; somar entre lojas ou meses não tem significado.",
    "aluguel_pct_vendas": "É um percentual; somar entre lojas ou meses não tem significado.",
}


# --------------------------------------------------------------------------- #
# infraestrutura de resposta
# --------------------------------------------------------------------------- #
def _envelope(repo: Repositorio, ferramenta: str, argumentos: dict,
              resultado: Any = None, ressalvas: list[str] | None = None,
              erro: str | None = None, de_sessao: list[str] | None = None,
              de_instrucao: list[str] | None = None) -> dict:
    """Monta o payload de uma ferramenta, com as ressalvas e o **escopo** de cada uma.

    `ressalvas` continua sendo a lista completa e é a única que o guardrail lê — ele
    colhe números de dentro dessas strings, então nada aqui pode encolher.

    O que os dois campos novos acrescentam é *peso*, não conteúdo:

      `ressalvas_de_sessao`    valem antes da pergunta (procedência, integridade, a
                               premissa da base). A tela mostra uma vez, no cabeçalho.
      `ressalvas_de_instrucao` são endereçadas ao modelo, não ao leitor — "OBRIGATÓRIO
                               verbalizar as premissas" é ordem de serviço da camada 2
                               e estava saindo impressa na resposta do usuário.

    Ambos são **subconjuntos** de `ressalvas`. Quem classifica é quem escreve a
    ressalva; a apresentação não adivinha escopo lendo a prosa.
    """
    payload = {
        "ferramenta": ferramenta,
        "argumentos": argumentos,
        "fonte": repo.procedencia.resumo(),
    }
    if erro is not None:
        payload["erro"] = erro
    else:
        payload["resultado"] = resultado
    payload["ressalvas"] = list(ressalvas or [])
    sessao = list(de_sessao or [])
    if repo.procedencia.aviso:
        payload["ressalvas"].insert(0, repo.procedencia.aviso)
        sessao.insert(0, repo.procedencia.aviso)
    if repo.avisos_integridade:
        avisos = [f"Integridade dos dados: {a}" for a in repo.avisos_integridade]
        payload["ressalvas"].extend(avisos)
        sessao.extend(avisos)
    payload["ressalvas_de_sessao"] = sessao
    instrucao = list(de_instrucao or [])
    fora_da_lista = [r for r in instrucao if r not in RESSALVAS_DE_INSTRUCAO]
    if fora_da_lista:
        # Erro de programação, e o único que apaga conteúdo da entrega sem deixar rastro.
        # Estourar aqui é barato; descobrir na banca que uma ressalva sumiu, não.
        raise ValueError(
            "ressalva classificada como instrução sem estar em RESSALVAS_DE_INSTRUCAO. "
            "Instrução é a única classe que some da tela — se isto é conteúdo para o "
            "leitor, não a classifique; se é ordem para o modelo, declare na constante, "
            f"onde a mudança aparece em diff. Fora da lista: {fora_da_lista}"
        )
    payload["ressalvas_de_instrucao"] = instrucao
    return payload


def ressalvas_de_sessao(repo: Repositorio) -> list[str]:
    """O que vale antes de qualquer pergunta — o cabeçalho da sessão.

    Existe para a tela poder se desenhar honestamente *antes* do primeiro turno, sem
    precisar chamar ferramenta nenhuma.
    """
    fora = []
    # A procedência é preenchida sob demanda, conforme cada artefato carrega. Antes da
    # primeira pergunta ela estaria vazia — e um cabeçalho que cala sobre a fixture no
    # exato momento em que a pessoa olha a tela é pior do que não ter cabeçalho. Tocar
    # o fato resolve: é o artefato que toda pergunta usa.
    try:
        _ = repo.fato
    except Exception:                       # a API traduz a ausência; aqui não estoura
        pass
    if repo.procedencia.aviso:
        fora.append(repo.procedencia.aviso)
    fora.extend(f"Integridade dos dados: {a}" for a in repo.avisos_integridade)
    fora.append(PREMISSA_MES_EVENTO)
    return fora


def _arredondar(x: Any, casas: int = 2) -> Any:
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return None if (math.isnan(x) or math.isinf(x)) else round(float(x), casas)
    return x


def _com_metricas(repo: Repositorio) -> pd.DataFrame:
    df = repo.fato.copy()
    df["vendas_por_visitante"] = df["vendas_m2"] / df["fluxo_mil"]
    df["aluguel_pct_vendas"] = 100.0 * df["aluguel_m2"] / df["vendas_m2"]
    return df


# --------------------------------------------------------------------------- #
# 1. query_data
# --------------------------------------------------------------------------- #
def query_data(repo: Repositorio, metrica: str, agregacao: str = "media",
               loja: str | None = None, mes: int | str | None = None) -> dict:
    """Respostas descritivas sobre os dados observados."""
    args = {"metrica": metrica, "agregacao": agregacao, "loja": loja, "mes": mes}

    if metrica not in METRICAS:
        return _envelope(repo, "query_data", args,
                         erro=f"métrica '{metrica}' não existe. Disponíveis: "
                              f"{', '.join(METRICAS)}")
    if agregacao not in AGREGACOES:
        return _envelope(repo, "query_data", args,
                         erro=f"agregação '{agregacao}' não existe. Disponíveis: "
                              f"{', '.join(AGREGACOES)}")
    try:
        loja_r = repo.resolver_loja(loja)
        mes_r = repo.resolver_mes(mes)
    except ValueError as e:
        return _envelope(repo, "query_data", args, erro=str(e))

    df = _com_metricas(repo)
    if loja_r:
        df = df[df["loja"] == loja_r]
    if mes_r:
        df = df[df["mes_num"] == mes_r]
    if df.empty:
        return _envelope(repo, "query_data", args, erro="nenhuma linha para esse recorte")

    args = {"metrica": metrica, "agregacao": agregacao, "loja": loja_r, "mes": mes_r}
    ressalvas: list[str] = []

    # Recusa: soma só faz sentido dentro de uma loja ao longo do tempo, e nem sempre.
    if agregacao == "soma":
        if loja_r is None and df["loja"].nunique() > 1:
            return _envelope(repo, "query_data", args, erro=_SEM_SOMA[metrica],
                             ressalvas=[_SEM_SOMA[metrica]])
        if metrica in ("vendas_por_visitante", "aluguel_pct_vendas"):
            return _envelope(repo, "query_data", args, erro=_SEM_SOMA[metrica],
                             ressalvas=[_SEM_SOMA[metrica]])
        ressalvas.append(
            "Soma ao longo dos meses de uma única loja: é um acumulado por m², não receita."
        )

    if metrica == "aluguel_m2":
        ressalvas.append(
            "O aluguel se comporta como atributo de loja, não como alavanca mensal: varia "
            "muito mais entre lojas do que dentro da mesma loja, e o único movimento no ano "
            "é o reajuste contratual de +3.43% em julho."
        )
    if metrica == "fluxo_mil":
        ressalvas.append(
            "'Fluxo de Visitantes (mil)' é por loja, não do shopping. Não é somável entre lojas."
        )
    de_sessao: list[str] = []
    if mes_r:
        # Colinearidade mês/evento: premissa da base, não novidade desta pergunta.
        #
        # Aqui vai a constante EXATA, não uma variante por mês. A variante ("O mês
        # Dezembro carrega o evento 'Natal': ...") era marcada como de sessão e depois
        # não aparecia em superfície nenhuma — o cabeçalho mostra a canônica, e as duas
        # strings nunca casavam. Uma revisão adversarial apontou que o teste do
        # invariante aceitava isso porque perguntava ao próprio payload: mesma tautologia
        # que já tinha sido fechada em `de_instrucao`, aberta na porta ao lado.
        #
        # Nada se perde: qual mês e qual evento estão nos `argumentos` e no `resultado`
        # do próprio payload, e a manchete os enuncia.
        ressalvas.append(PREMISSA_MES_EVENTO)
        de_sessao.append(PREMISSA_MES_EVENTO)

    serie = df[metrica]
    if agregacao == "ranking":
        eixo = "mes_num" if loja_r else "loja"
        g = df.groupby(eixo, sort=False)[metrica].mean().sort_values(ascending=False)
        itens = [{eixo: (repo.nome_mes(k) if eixo == "mes_num" else k),
                  metrica: _arredondar(v), "posicao": i + 1}
                 for i, (k, v) in enumerate(g.items())]
        resultado = {"ranking": itens, "eixo": eixo, "n": len(itens)}
    elif agregacao == "lista":
        resultado = {"linhas": [
            {"loja": r.loja, "mes_num": int(r.mes_num), "mes_nome": r.mes_nome,
             "evento": r.evento, metrica: _arredondar(getattr(r, metrica))}
            for r in df.itertuples()], "n": len(df)}
    else:
        fn = {"media": serie.mean, "mediana": serie.median, "soma": serie.sum,
              "maximo": serie.max, "minimo": serie.min}[agregacao]
        valor = _arredondar(float(fn()))
        resultado = {"valor": valor, "metrica": metrica, "agregacao": agregacao,
                     "n_observacoes": int(len(serie))}
        if agregacao in ("maximo", "minimo"):
            linha = df.loc[serie.idxmax() if agregacao == "maximo" else serie.idxmin()]
            resultado["onde"] = {"loja": linha["loja"], "mes_num": int(linha["mes_num"]),
                                 "mes_nome": linha["mes_nome"], "evento": linha["evento"]}

    resultado["descricao_metrica"] = METRICAS[metrica]
    resultado["rotulo_curto"] = METRICAS_CURTAS[metrica]
    return _envelope(repo, "query_data", args, resultado, ressalvas, de_sessao=de_sessao)


# --------------------------------------------------------------------------- #
# 2. forecast_sales
# --------------------------------------------------------------------------- #
def _mes_futuro(mes: int | str | None) -> tuple[int | str | None, int]:
    """Aceita mês além de 12 e o traduz em (mês 1..12, anos à frente).

    Um modelo pedindo 'janeiro do ano que vem' costuma mandar `mes=13`, que é uma
    leitura legítima de horizonte. Recusar isso mata a pergunta de projeção — e foi
    exatamente o que aconteceu ao gravar a demo com o llama3.1.
    """
    if mes is None or isinstance(mes, bool):
        return mes, 0
    texto = str(mes).strip()
    if not texto.lstrip("+-").isdigit():
        return mes, 0
    n = int(texto)
    if 1 <= n <= 12:
        return n, 0
    if 13 <= n <= 120:
        return ((n - 1) % 12) + 1, (n - 1) // 12
    return mes, 0


def forecast_sales(repo: Repositorio, loja: str | None = None,
                   mes: int | str | None = None, horizonte: int = 1) -> dict:
    """Projeção pelo modelo sazonal congelado. Devolve ponto, intervalo e premissas."""
    args = {"loja": loja, "mes": mes, "horizonte": horizonte}
    mes, anos_a_frente = _mes_futuro(mes)
    try:
        loja_r = repo.resolver_loja(loja)
        mes_r = repo.resolver_mes(mes)
        horizonte = max(1, min(12, int(horizonte)))
    except (ValueError, TypeError) as e:
        return _envelope(repo, "forecast_sales", args, erro=str(e))

    modelo = repo.modelo_sazonal
    mult = {int(k): float(v) for k, v in modelo["multiplicadores_mes"].items()}
    sigma = float(modelo.get("residuo_sigma", 0.0) or 0.0)
    # normaliza pela média geométrica: a projeção reproduz o patamar anual observado
    centro = float(np.exp(np.mean(np.log(list(mult.values())))))
    mult_norm = {m: v / centro for m, v in mult.items()}

    meses = ([mes_r] if mes_r else
             [((mes_r or 0) + i) % 12 + 1 for i in range(horizonte)][:horizonte])
    if not mes_r:
        meses = list(range(1, horizonte + 1))

    df = repo.fato
    alvos = [loja_r] if loja_r else repo.lojas
    projecoes = []
    for m in meses:
        pontos = []
        for lj in alvos:
            obs = df[df["loja"] == lj]["vendas_m2"].to_numpy()
            nivel = float(np.exp(np.mean(np.log(obs))))  # patamar anual da loja
            pontos.append(nivel * mult_norm[m])
        ponto = float(np.mean(pontos))
        projecoes.append({
            "mes_num": m,
            "mes_nome": repo.nome_mes(m),
            "evento": repo.mapa_mes_evento.get(m),
            "multiplicador_mes": _arredondar(mult_norm[m], 4),
            "vendas_m2_projetada": _arredondar(ponto),
            "intervalo_95": [_arredondar(ponto * math.exp(-1.96 * sigma)),
                             _arredondar(ponto * math.exp(1.96 * sigma))],
            "escopo": loja_r or f"média das {len(alvos)} lojas",
        })

    val = modelo.get("validacao", {})
    # A premissa que precisa ser lida mesmo por quem não abrir a lista inteira. Declarada
    # aqui, uma vez, e reaproveitada na lista abaixo: a apresentação promove esta a linha
    # de destaque sem que ninguém precise adivinhar um índice.
    premissa_principal = (
        "Isto é extrapolação estruturada do padrão sazonal observado, NÃO previsão validada "
        "fora da amostra: há um único ciclo sazonal e nenhum ano de holdout."
    )
    premissas = [
        "O patamar de base é a média geométrica observada da loja no único ano de dados; "
        "a projeção assume que esse patamar não muda.",
        "Não há inflação, reajuste de preço, abertura/fechamento de loja nem mudança de mix "
        "embutidos.",
        "O efeito de cada mês foi estimado com UMA observação por mês. Mês e evento são o "
        "mesmo regressor — a projeção de dezembro é 'dezembro-com-Natal', não Natal isolado.",
        premissa_principal,
        f"O intervalo de 95% reflete apenas a dispersão residual do ajuste "
        f"(sigma={_arredondar(sigma, 4)} em log); não cobre incerteza dos parâmetros nem "
        f"risco de mudança de patamar. O intervalo real é mais largo do que este.",
    ]
    if val.get("mae_pct") is not None:
        premissas.append(
            f"A validação {val.get('metodo', 'leave-one-store-out')} deu MAE de "
            f"{_arredondar(val['mae_pct'])}%, e testa apenas a transferência do padrão "
            f"sazonal entre lojas — não a previsão de um ano futuro."
        )

    if anos_a_frente:
        premissas.append(
            f"O mês pedido caiu além de dezembro, então foi lido como o mesmo mês "
            f"{anos_a_frente} ano(s) à frente. O modelo é puramente sazonal: ele repete o "
            f"mesmo padrão anual, sem tendência de crescimento — projetar mais longe não "
            f"muda o número, só aumenta o risco de o patamar ter mudado."
        )

    resultado = {
        "projecoes": projecoes,
        "modelo": modelo.get("tipo"),
        "r2_in_sample": modelo.get("r2_in_sample"),
        "nivel_confianca_pct": NIVEL_CONFIANCA_PCT,
        "anos_a_frente": anos_a_frente,
        "premissas": premissas,
        "premissa_principal": premissa_principal,
    }
    instrucao = "OBRIGATÓRIO verbalizar as premissas: uma projeção sem elas é enganosa."
    ressalvas = [
        instrucao,
        "R² alto aqui é ajuste DENTRO da amostra sobre um ano de dados lisos. Não é acurácia "
        "de previsão. Nunca apresente o R² como '% de acerto'.",
    ]
    # A primeira é ordem de serviço para o modelo, não informação para o leitor — e vinha
    # sendo impressa na resposta, do lado das premissas que ela manda verbalizar.
    return _envelope(repo, "forecast_sales", args, resultado, ressalvas,
                     de_instrucao=[instrucao])


# --------------------------------------------------------------------------- #
# 3. scenario_impact
# --------------------------------------------------------------------------- #
def scenario_impact(repo: Repositorio, variacao_fluxo_pct: float,
                    loja: str | None = None, mes: int | str | None = None) -> dict:
    """Cenário condicional pelo modelo de elasticidade."""
    args = {"variacao_fluxo_pct": variacao_fluxo_pct, "loja": loja, "mes": mes}
    try:
        v = float(variacao_fluxo_pct)
        loja_r = repo.resolver_loja(loja)
        mes_r = repo.resolver_mes(mes)
    except (ValueError, TypeError) as e:
        return _envelope(repo, "scenario_impact", args, erro=str(e))
    if not math.isfinite(v):
        return _envelope(repo, "scenario_impact", args,
                         erro="variação de fluxo precisa ser um número finito")
    if v <= -100:
        return _envelope(repo, "scenario_impact", args,
                         erro="variação de fluxo <= -100% não faz sentido")

    # Faixa de variação de fluxo realmente observada dentro das lojas — é o que dá
    # sentido a "dentro" e "fora" da faixa em que a elasticidade foi estimada.
    ampl = repo.fato.groupby("loja")["fluxo_mil"].apply(lambda s: s.max() / s.min() - 1.0)
    ampl_max = 100.0 * float(ampl.max())

    # A gramática restringe a FORMA do argumento, não a faixa: GBNF não expressa
    # `minimum`/`maximum`. Então `variacao de fluxo 100000` chegava até aqui e saía como
    # `variacao_vendas_pct=46585.95` — um número absurdo, entregue ao usuário com uma
    # ressalva de extrapolação anexada, como se ressalva consertasse. Além de um certo
    # múltiplo da amplitude observada não existe extrapolação, existe nonsense; e a regra
    # desta lane é recusar em vez de entregar número que não se sustenta. O erro nomeia os
    # dois números para o modelo poder se corrigir sozinho. Ver CONTRATO-ISSUES #26.
    if abs(v) > LIMITE_EXTRAPOLACAO * ampl_max:
        return _envelope(
            repo, "scenario_impact", args,
            erro=(f"variação de fluxo de {_arredondar(v)}% está {LIMITE_EXTRAPOLACAO}x além "
                  f"da maior amplitude de fluxo observada dentro de uma loja no ano "
                  f"({_arredondar(ampl_max)}%). A elasticidade não sustenta um cenário "
                  f"desse tamanho — o resultado seria aritmética, não estimativa. Use uma "
                  f"variação até {_arredondar(LIMITE_EXTRAPOLACAO * ampl_max)}%."))

    modelo = repo.modelo_elasticidade
    e = float(modelo["elasticidade"])
    ic = modelo.get("ic95") or [e, e]
    fator = 1.0 + v / 100.0

    def delta_pct(elast: float) -> float:
        return (fator ** elast - 1.0) * 100.0

    d = delta_pct(e)
    d_lo, d_hi = sorted([delta_pct(float(ic[0])), delta_pct(float(ic[1]))])

    resultado = {
        "variacao_fluxo_pct": _arredondar(v),
        "elasticidade_usada": _arredondar(e, 4),
        "ic95_elasticidade": [_arredondar(float(ic[0]), 4), _arredondar(float(ic[1]), 4)],
        "variacao_vendas_pct": _arredondar(d),
        "variacao_vendas_pct_ic95": [_arredondar(d_lo), _arredondar(d_hi)],
        "nivel_confianca_pct": NIVEL_CONFIANCA_PCT,
        "escopo": loja_r or "todas as lojas",
        "mes": repo.nome_mes(mes_r) if mes_r else None,
    }

    # Base observada, quando o recorte identifica linhas.
    df = repo.fato
    if loja_r:
        df = df[df["loja"] == loja_r]
    if mes_r:
        df = df[df["mes_num"] == mes_r]
    if not df.empty:
        base = float(df["vendas_m2"].mean())
        novo = base * (1.0 + d / 100.0)
        resultado["base_observada_vendas_m2"] = _arredondar(base)
        resultado["vendas_m2_no_cenario"] = _arredondar(novo)
        resultado["delta_vendas_m2"] = _arredondar(novo - base)
        resultado["base_observada_fluxo_mil"] = _arredondar(float(df["fluxo_mil"].mean()))

    ressalvas = [
        f"A elasticidade de {_arredondar(e, 2)} é uma ASSOCIAÇÃO medida dentro da loja entre "
        f"fluxo e vendas no ano observado. Não é o efeito causal de uma campanha.",
        "O cenário só vale se a campanha de fato mover o fluxo na magnitude informada — o "
        "modelo não prevê se ela vai conseguir isso, nem o custo dela.",
        "A composição do fluxo importa: nos meses de pico as vendas por visitante CAEM "
        "(os eventos trazem gente, não ticket). Uma campanha que traga público de ticket "
        "menor entrega menos do que este número.",
        # O valor sai do modelo, não da memória de quem escreveu a frase. Estava fixo em
        # "~1.36" enquanto `modelo_elasticidade.json` trazia 0.9569 e o relatório imprimia
        # ~0,96 para o MESMO fenômeno — agente e entrega se contradiziam num número, e a
        # §6.1 do relatório convida o avaliador a lê-los lado a lado.
        f"O modelo é log(vendas) ~ FE loja + log(fluxo), sem efeito de mês — mês e fluxo "
        f"são colineares e incluir os dois muda a elasticidade para "
        f"{_arredondar(float(modelo['elasticidade_com_fe_mes']), 2)}."
        if modelo.get("elasticidade_com_fe_mes") is not None else
        "O modelo é log(vendas) ~ FE loja + log(fluxo), sem efeito de mês — mês e fluxo "
        "são colineares, e incluir os dois desloca a elasticidade.",
    ]
    if abs(v) > ampl_max:
        ressalvas.append(
            f"EXTRAPOLAÇÃO: a maior amplitude de fluxo observada dentro de uma loja no ano é "
            f"de {_arredondar(ampl_max)}%. Uma variação de {_arredondar(v)}% está fora da "
            f"faixa em que a elasticidade foi estimada."
        )
    if mes_r:
        ressalvas.append(
            f"Recorte em {repo.nome_mes(mes_r)} usa a base observada daquele mês, que já "
            f"contém o evento '{repo.mapa_mes_evento.get(mes_r, '?')}'. O cenário é "
            f"incremental sobre isso, não substitutivo."
        )
    return _envelope(repo, "scenario_impact", args, resultado, ressalvas)


# --------------------------------------------------------------------------- #
# 4. event_effect
# --------------------------------------------------------------------------- #
def event_effect(repo: Repositorio, mes: int | str) -> dict:
    """Multiplicador sazonal do mês, com a ressalva de confundimento já no payload."""
    args = {"mes": mes}
    try:
        mes_r = repo.resolver_mes(mes)
    except ValueError as e:
        return _envelope(repo, "event_effect", args, erro=str(e))
    if mes_r is None:
        return _envelope(repo, "event_effect", args, erro="informe o mês (1..12 ou o nome)")

    args = {"mes": mes_r}
    evento = repo.mapa_mes_evento.get(mes_r, "?")
    mult = {int(k): float(v) for k, v in repo.modelo_sazonal["multiplicadores_mes"].items()}
    centro = float(np.exp(np.mean(np.log(list(mult.values())))))
    m_norm = mult[mes_r] / centro

    linha = repo.serie_mensal[repo.serie_mensal["mes_num"] == mes_r]
    obs: dict[str, Any] = {}
    if not linha.empty:
        r = linha.iloc[0]
        obs = {
            "indice_vendas": _arredondar(float(r["indice_vendas"]), 4),
            "indice_fluxo": _arredondar(float(r["indice_fluxo"]), 4),
            "vendas_por_visitante": _arredondar(float(r["vendas_por_visitante"])),
            "variacao_vendas_pct_vs_media_anual": _arredondar(
                100.0 * (float(r["indice_vendas"]) - 1.0)),
            "variacao_fluxo_pct_vs_media_anual": _arredondar(
                100.0 * (float(r["indice_fluxo"]) - 1.0)),
        }
        vpv_medio = float(repo.serie_mensal["vendas_por_visitante"].mean())
        ivpv_bruto = float(r["vendas_por_visitante"]) / vpv_medio
        obs["indice_vendas_por_visitante"] = _arredondar(ivpv_bruto, 4)
        # A forma percentual entra no payload pelo mesmo motivo que as duas irmãs
        # acima, e por um motivo medido: com só o índice (0.9482), o modelo escrevia
        # "94,82% da média anual" — a mesma afirmação, na unidade que um humano lê —
        # e o verificador de proveniência tratava como órfão, porque ele confere
        # grafia, não valor. Custou 2 refações em 15 execuções da avaliação-vitrine
        # com qwen3.5:9b, num turno CORRETO, e apareceu como 19,7s de mediana no caso
        # `evento` contra ~10s nos outros.
        #
        # O conserto é aqui e não no verificador de propósito. Alargá-lo para aceitar
        # "razão x 100" quebraria `test_nao_converte_proporcao_em_percentual`, que
        # existe por uma razão que continua de pé: uma elasticidade de 0.93 escrita
        # como "93%" é abuso de unidade, e por regex não há como distinguir a razão
        # (onde x100 é correto) do coeficiente (onde não é). A ferramenta sabe qual
        # das duas ela está emitindo; o verificador não. Corrigido na fonte, não com
        # lista de exceção.
        #
        # As duas formas percentuais entram porque são as duas redações que o modelo
        # de fato produz: o NÍVEL ("ficam em 94,82% da média anual", que foi a frase
        # reprovada) e a VARIAÇÃO ("5,18% abaixo"), esta última simétrica às duas
        # irmãs acima. Ambas são verdadeiras sobre a mesma quantidade; publicar as
        # duas custa dois campos e remove a única redação correta que era barrada.
        obs["vendas_por_visitante_pct_da_media_anual"] = _arredondar(
            100.0 * ivpv_bruto)
        obs["variacao_vendas_por_visitante_pct_vs_media_anual"] = _arredondar(
            100.0 * (ivpv_bruto - 1.0))

    resultado = {
        "mes_num": mes_r,
        "mes_nome": repo.nome_mes(mes_r),
        "evento": evento,
        "multiplicador_mes": _arredondar(m_norm, 4),
        "leitura": (
            f"{repo.nome_mes(mes_r)} roda a {_arredondar(m_norm, 4)}x a média anual de "
            f"vendas/m² — efeito conjunto do mês e do evento '{evento}'."
        ),
        "observado": obs,
    }

    ressalvas = [
        f"CONFUNDIMENTO — precisa ser dito em voz alta: nesta base evento e mês são "
        f"perfeitamente colineares. São 12 eventos para 12 meses, um evento por mês. "
        f"O multiplicador de {_arredondar(m_norm, 4)} é o efeito de "
        f"'{repo.nome_mes(mes_r)} COM {evento}' — não é o efeito de '{evento}' isolado, e "
        f"não existe nesta base nenhum jeito de separar os dois.",
        f"Para isolar '{evento}' seria preciso um mês com o evento e outro sem, ou vários "
        f"anos com datas móveis. Com um ano e um evento por mês, é impossível.",
        "O multiplicador vem de UMA observação por mês (média de 10 lojas naquele mês). "
        "Não há erro-padrão temporal para ele.",
    ]
    if obs.get("indice_vendas_por_visitante") is not None:
        ivpv = obs["indice_vendas_por_visitante"]
        # A ressalva cita as DUAS formas — índice e porcentagem — porque o modelo
        # reescreve a ressalva na unidade que ele julga legível, e as duas precisam
        # ter origem para ele não ser reprovado por converter certo.
        pct = obs["variacao_vendas_por_visitante_pct_vs_media_anual"]
        if ivpv < 1.0:
            ressalvas.append(
                f"As vendas por visitante em {repo.nome_mes(mes_r)} ficam em {ivpv} da média "
                f"anual ({pct}% em relação a ela): este mês traz MAIS GENTE, não ticket "
                f"maior. O ganho vem de fluxo."
            )
        else:
            ressalvas.append(
                f"As vendas por visitante em {repo.nome_mes(mes_r)} ficam em {ivpv} da média "
                f"anual (+{pct}% em relação a ela): aqui o ticket por visitante é "
                f"relativamente maior."
            )
    return _envelope(repo, "event_effect", args, resultado, ressalvas)


# --------------------------------------------------------------------------- #
# 5. get_model_card
# --------------------------------------------------------------------------- #
def get_model_card(repo: Repositorio) -> dict:
    """Metodologia, limitações e a lista do que o agente NÃO pode responder."""
    card = dict(repo.model_card)
    resultado = {
        # A forma da base entra no payload porque as recusas a citam: sem isso, um
        # "as 120 observações" na resposta seria um numeral sem proveniência.
        "n_observacoes": int(len(repo.fato)),
        "n_lojas": int(repo.fato["loja"].nunique()),
        "n_meses": int(repo.fato["mes_num"].nunique()),
        "pode_afirmar": card.get("pode_afirmar", []),
        "nao_pode_afirmar": card.get("nao_pode_afirmar", []),
        "dados_que_eu_pediria": card.get("dados_que_eu_pediria", []),
        "avisos_de_uso": card.get("avisos_de_uso", []),
        "modelos": {
            "sazonal": {
                "tipo": repo.modelo_sazonal.get("tipo"),
                "r2_in_sample": repo.modelo_sazonal.get("r2_in_sample"),
                "validacao": repo.modelo_sazonal.get("validacao"),
                "nao_validavel": repo.modelo_sazonal.get("nao_validavel"),
            },
            "elasticidade": {
                "tipo": repo.modelo_elasticidade.get("tipo"),
                "elasticidade": repo.modelo_elasticidade.get("elasticidade"),
                "ic95": repo.modelo_elasticidade.get("ic95"),
                "aviso": repo.modelo_elasticidade.get("aviso"),
            },
            "pca": {
                "agrupado": repo.pca.get("agrupado", {}).get("interpretacao"),
                "within": repo.pca.get("within", {}).get("interpretacao"),
                "var_explicada_pc1_agrupado": (
                    repo.pca.get("agrupado", {}).get("var_explicada") or [None])[0],
                "cargas_pc1_agrupado": repo.pca.get("agrupado", {}).get("cargas_pc1"),
            },
        },
        "escopo_do_agente": (
            "Só respondo sobre esta base: 10 lojas, 12 meses, vendas/m², aluguel/m², fluxo "
            "de visitantes por loja e o evento de cada mês. Não tenho dados externos, "
            "macroeconomia, concorrência, nem nada fora deste recorte."
        ),
    }
    ressalvas = [
        "Este cartão é a fonte da verdade sobre o que pode e o que não pode ser afirmado.",
        "R² alto não é acurácia de previsão. Os dados são lisos e há um único ciclo sazonal.",
    ]
    return _envelope(repo, "get_model_card", {}, resultado, ressalvas)


# --------------------------------------------------------------------------- #
# registro e despacho
# --------------------------------------------------------------------------- #
FERRAMENTAS: dict[str, Callable[..., dict]] = {
    "query_data": query_data,
    "forecast_sales": forecast_sales,
    "scenario_impact": scenario_impact,
    "event_effect": event_effect,
    "get_model_card": get_model_card,
}


def executar(repo: Repositorio, nome: str, argumentos: dict | None = None) -> dict:
    """Despacha uma chamada de ferramenta. Nunca levanta exceção: erro vira payload."""
    argumentos = dict(argumentos or {})
    fn = FERRAMENTAS.get(nome)
    if fn is None:
        return _envelope(repo, nome, argumentos,
                         erro=f"ferramenta '{nome}' não existe. Disponíveis: "
                              f"{', '.join(FERRAMENTAS)}")
    try:
        return fn(repo, **argumentos)
    except TypeError as e:
        return _envelope(repo, nome, argumentos, erro=f"argumentos inválidos: {e}")
    except Exception as e:  # nunca derruba a demo
        return _envelope(repo, nome, argumentos,
                         erro=f"falha ao executar '{nome}': {type(e).__name__}: {e}")


ESPECIFICACOES: list[dict] = [
    {
        "name": "query_data",
        "description": (
            "Consulta descritiva sobre os dados OBSERVADOS (10 lojas x 12 meses). Use para "
            "qualquer pergunta sobre o que aconteceu: rankings, máximos, médias, comparações "
            "entre lojas ou meses."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "metrica": {"type": "string", "enum": list(METRICAS),
                            "description": "métrica a consultar"},
                "agregacao": {"type": "string", "enum": AGREGACOES,
                              "description": "como agregar. 'ranking' ordena lojas (ou meses, "
                                             "se loja for informada)."},
                "loja": {"type": "string", "description": "filtra por loja; omita para todas"},
                "mes": {"type": "integer", "minimum": 1, "maximum": 12,
                        "description": "filtra por mês 1..12; omita para o ano todo"},
            },
            "required": ["metrica", "agregacao"],
        },
    },
    {
        "name": "forecast_sales",
        "description": (
            "Projeta vendas/m² futuras pelo modelo sazonal congelado. Devolve ponto, "
            "intervalo de 95% e um campo 'premissas' que VOCÊ É OBRIGADO A VERBALIZAR na "
            "resposta."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "loja": {"type": "string", "description": "loja; omita para a média das 10"},
                "mes": {"type": "integer", "minimum": 1, "maximum": 12,
                        "description": "mês alvo 1..12"},
                "horizonte": {"type": "integer", "minimum": 1, "maximum": 12,
                              "description": "quantos meses projetar quando 'mes' for omitido"},
            },
            "required": [],
        },
    },
    {
        "name": "scenario_impact",
        "description": (
            "Cenário condicional: qual seria o impacto em vendas de uma variação no fluxo de "
            "visitantes (ex.: uma campanha). Usa o modelo de elasticidade."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "variacao_fluxo_pct": {"type": "number",
                                       "description": "variação do fluxo em %, ex. 15 para +15%"},
                "loja": {"type": "string", "description": "loja; omita para todas"},
                "mes": {"type": "integer", "minimum": 1, "maximum": 12, "description": "mês 1..12"},
            },
            "required": ["variacao_fluxo_pct"],
        },
    },
    {
        "name": "event_effect",
        "description": (
            "Efeito sazonal de um mês e do evento que ocorre nele. O payload já vem com a "
            "ressalva de confundimento mês/evento, que VOCÊ É OBRIGADO A REPRODUZIR."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "mes": {"type": "integer", "minimum": 1, "maximum": 12,
                        "description": "mês 1..12"},
            },
            "required": ["mes"],
        },
    },
    {
        "name": "get_model_card",
        "description": (
            "Metodologia, limitações e a lista do que NÃO pode ser afirmado. Chame sempre que "
            "a pergunta tocar em causalidade, acurácia, ou algo que pareça fora do escopo."
        ),
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
]
