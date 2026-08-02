"""The findings that survive this data — and the one that becomes the slide.

**Events bring people, not ticket.** Sales per visitor, indexed to the annual
mean: the two biggest sales months of the year, November and December, sit
*below* 1.0. March, the only month with no event at all, sits above it. Events
move footfall; the money each visitor leaves behind barely moves, and at the
peaks it moves slightly down.

This is genuinely identifiable, unlike "the impact of Christmas" — the 12 events
occupy 12 distinct months, so no method separates the Christmas effect from the
December effect. Sales per visitor is a ratio of two observed columns and needs
no identifying assumption at all.

**March is the addressable month.** The only event-free month, and the year's
joint-lowest in sales. With an elasticity near 1, a low-season campaign that
lifts flow buys almost proportional sales.

Two estimators are reported for the per-visitor index, because they disagree in
the third decimal and the headline number should be reproducible:
- `media_das_razoes` — sales/visitor per store, then averaged. Each store weighs
  the same. This matches the figures in docs/CONTRATO.md and is the headline.
- `razao_das_medias` — mean sales / mean flow across stores. Bigger stores weigh
  more. Same conclusion, third decimal differs.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from .io import NUMERICAS, demean_por_loja


def _indexar(s: pd.Series) -> pd.Series:
    return s / s.mean()


def perfil_mensal(df: pd.DataFrame) -> dict:
    d = df.copy()
    d["vendas_por_visitante"] = d["vendas_m2"] / d["fluxo_mil"]

    chave = (
        d[["mes_num", "mes_nome", "evento"]].drop_duplicates().set_index("mes_num")
    )
    vendas = d.groupby("mes_num")["vendas_m2"].mean()
    fluxo = d.groupby("mes_num")["fluxo_mil"].mean()
    vpv_media_razoes = d.groupby("mes_num")["vendas_por_visitante"].mean()
    vpv_razao_medias = vendas / fluxo

    idx_vendas = _indexar(vendas)
    idx_fluxo = _indexar(fluxo)
    idx_vpv = _indexar(vpv_media_razoes)
    idx_vpv_alt = _indexar(vpv_razao_medias)

    meses = {}
    for m in sorted(d["mes_num"].unique()):
        meses[str(int(m))] = {
            "mes_nome": chave.loc[m, "mes_nome"],
            "evento": chave.loc[m, "evento"],
            "vendas_m2_media": round(float(vendas.loc[m]), 2),
            "fluxo_mil_medio": round(float(fluxo.loc[m]), 3),
            "indice_vendas": round(float(idx_vendas.loc[m]), 4),
            "indice_fluxo": round(float(idx_fluxo.loc[m]), 4),
            "indice_vendas_por_visitante": round(float(idx_vpv.loc[m]), 4),
            "indice_vendas_por_visitante_razao_das_medias": round(
                float(idx_vpv_alt.loc[m]), 4
            ),
        }
    return meses


def eventos_trazem_gente(meses: dict) -> dict:
    ordenado = sorted(
        meses.items(), key=lambda kv: kv[1]["indice_vendas_por_visitante"]
    )
    picos = ["11", "12"]
    return {
        "achado": "eventos trazem gente, não ticket",
        "evidencia": {
            m: {
                "mes_nome": meses[m]["mes_nome"],
                "evento": meses[m]["evento"],
                "indice_vendas": meses[m]["indice_vendas"],
                "indice_fluxo": meses[m]["indice_fluxo"],
                "indice_vendas_por_visitante": meses[m][
                    "indice_vendas_por_visitante"
                ],
            }
            for m in ["9", "3", "11", "12", "1"]
        },
        "picos_abaixo_da_media": {
            m: meses[m]["indice_vendas_por_visitante"] for m in picos
        },
        "leitura": (
            # Two decimals: November is +22.55%, exactly on the rounding
            # boundary, and lanes printing it to one decimal would look like
            # they disagree. See docs/_processo/CONTRATO-ISSUES.md #8c.
            "Novembro e Dezembro são os dois maiores meses de vendas do ano "
            f"(+{(meses['11']['indice_vendas'] - 1) * 100:.2f}% e "
            f"+{(meses['12']['indice_vendas'] - 1) * 100:.2f}%) e mesmo assim têm "
            "vendas por visitante ABAIXO da média anual "
            f"({meses['11']['indice_vendas_por_visitante']:.3f} e "
            f"{meses['12']['indice_vendas_por_visitante']:.3f}). O pico vem do fluxo, "
            "não do ticket. Campanha de evento é máquina de tráfego; quem quiser "
            "ticket precisa de outra alavanca."
        ),
        "menor_vendas_por_visitante": {
            "mes": ordenado[0][1]["mes_nome"],
            "indice": ordenado[0][1]["indice_vendas_por_visitante"],
        },
        "por_que_isso_e_identificavel": (
            "É razão de duas colunas observadas, sem suposição de identificação. Já "
            "'impacto do Natal' não é identificável: os 12 eventos ocupam 12 meses "
            "distintos, então o efeito do Natal e o efeito de dezembro são o mesmo "
            "número e nenhum método os separa."
        ),
        "estimador": (
            "índice pela média das razões vendas/visitante por loja (cada loja pesa "
            "igual); a razão das médias está em perfil_mensal e muda só a 3ª casa"
        ),
    }


def cenario_marco(df: pd.DataFrame, meses: dict, elasticidade: float) -> dict:
    """Low-season campaign in March, priced in R$/m²."""
    marco = df[df["mes_num"] == 3]
    vendas_marco = float(marco["vendas_m2"].mean())
    fluxo_marco = float(marco["fluxo_mil"].mean())

    linhas = []
    for lift in (0.05, 0.10, 0.15, 0.20):
        ganho_pct = (1 + lift) ** elasticidade - 1
        linhas.append(
            {
                "lift_fluxo_pct": round(lift * 100, 1),
                "ganho_vendas_pct": round(ganho_pct * 100, 2),
                "vendas_m2_projetada": round(vendas_marco * (1 + ganho_pct), 2),
                "ganho_r$_por_m2": round(vendas_marco * ganho_pct, 2),
            }
        )

    por_loja = {}
    for loja, d in marco.groupby("loja"):
        v = float(d["vendas_m2"].iloc[0])
        ganho = (1.10) ** elasticidade - 1
        por_loja[loja] = round(v * ganho, 2)

    base = next(l for l in linhas if l["lift_fluxo_pct"] == 10.0)
    return {
        "cenario": "campanha de baixa temporada em março",
        "por_que_marco": (
            "único mês sem evento no calendário e o mais fraco do ano junto com "
            f"janeiro: vendas {(meses['3']['indice_vendas'] - 1) * 100:.1f}% e fluxo "
            f"{(meses['3']['indice_fluxo'] - 1) * 100:.1f}% contra a média anual. É o "
            "buraco que a operação pode atacar sem competir com um evento já existente."
        ),
        "elasticidade_usada": round(elasticidade, 4),
        "base_marco": {
            "vendas_m2_media": round(vendas_marco, 2),
            "fluxo_mil_medio": round(fluxo_marco, 3),
        },
        "grade": linhas,
        "manchete": (
            f"+10% de fluxo em março ≈ +{base['ganho_vendas_pct']:.1f}% de vendas, ou "
            f"+R$ {base['ganho_r$_por_m2']:.2f} por m² no mês, contra uma base de "
            f"R$ {vendas_marco:.2f}/m²."
        ),
        "ganho_r$_por_m2_por_loja_lift10": por_loja,
        "ressalvas": [
            "é uma leitura do modelo condicional, não um efeito de campanha medido — "
            "não há verba de campanha nos dados, então nada aqui estima ROI",
            "converter R$/m² em R$ totais exige a área (GLA) de cada loja, que não "
            "está na base; por isso GLA encabeça a lista de dados que eu pediria",
            "a elasticidade vem de variação sazonal do fluxo; supor que fluxo induzido "
            "por campanha gasta como fluxo sazonal é uma extrapolação, e o achado "
            "'eventos trazem gente, não ticket' sugere que o ticket induzido tende a "
            "ser igual ou menor",
        ],
    }


def gerar_insights(df: pd.DataFrame, elasticidade: float) -> dict:
    meses = perfil_mensal(df)
    marco = float(meses["3"]["indice_vendas"])
    return {
        "perfil_mensal": meses,
        "eventos_trazem_gente_nao_ticket": eventos_trazem_gente(meses),
        "cenario_marco": cenario_marco(df, meses, elasticidade),
        "extremos_do_ano": {
            "maior_vendas": {
                "mes": meses["12"]["mes_nome"],
                "evento": meses["12"]["evento"],
                "indice_vendas": meses["12"]["indice_vendas"],
            },
            "segundo_maior_vendas": {
                "mes": meses["11"]["mes_nome"],
                "evento": meses["11"]["evento"],
                "indice_vendas": meses["11"]["indice_vendas"],
            },
            "menor_vendas": {
                "mes": meses["3"]["mes_nome"],
                "evento": meses["3"]["evento"],
                "indice_vendas": round(marco, 4),
                "indice_fluxo": meses["3"]["indice_fluxo"],
            },
        },
        "fluxo_e_sinal_do_shopping": sinal_do_shopping(df),
    }


def sinal_do_shopping(df: pd.DataFrame) -> dict:
    """Flow moves together across stores — it is a mall signal, not a store one."""
    piv = df.pivot(index="mes_num", columns="loja", values="fluxo_mil")
    c = piv.corr().to_numpy(dtype=float)
    fora = c[np.triu_indices_from(c, k=1)]
    return {
        "corr_minima_entre_lojas": round(float(fora.min()), 4),
        "corr_mediana_entre_lojas": round(float(np.median(fora)), 4),
        "n_pares": int(fora.size),
        "leitura": (
            "as 10 lojas sobem e descem juntas no fluxo — correlação mínima "
            f"{fora.min():.3f} entre qualquer par. O fluxo é um sinal do shopping, não "
            "de cada loja. Consequência operacional: a alavanca de tráfego é do "
            "shopping, e é ela que sustenta o cenário de março. Consequência "
            "estatística: fluxo e mês são quase a mesma variável, e é por isso que os "
            "dois modelos ficam separados."
        ),
    }


# -------------------------------------------------------------------------- #
# por que o aluguel NÃO é alavanca: Why rent is not a lever — three independent reasons. (ex-src/analysis/rent_diagnostics.py)
# -------------------------------------------------------------------------- #
def _corr_within_media_por_loja(df: pd.DataFrame, a: str, b: str) -> float:
    """Mean of the 10 per-store correlations. Each store weighs the same."""
    return float(
        df.groupby("loja")
        .apply(lambda d: d[a].corr(d[b]), include_groups=False)
        .mean()
    )


def _corr_within_demeanado(df: pd.DataFrame, a: str, b: str) -> float:
    """Correlation of the store-demeaned series pooled — the within estimator."""
    dm = demean_por_loja(df, list(NUMERICAS))
    return float(dm[a].corr(dm[b]))


def correlacoes(df: pd.DataFrame) -> dict:
    pares = [("vendas_m2", "aluguel_m2"), ("vendas_m2", "fluxo_mil")]
    saida = {}
    for a, b in pares:
        saida[f"{a}~{b}"] = {
            "agrupada": round(float(df[a].corr(df[b])), 4),
            "within_media_das_correlacoes_por_loja": round(
                _corr_within_media_por_loja(df, a, b), 4
            ),
            "within_demeanado": round(_corr_within_demeanado(df, a, b), 4),
        }
    saida["estimadores"] = (
        "'within_media_das_correlacoes_por_loja' calcula uma correlação por loja e "
        "tira a média das 10 — cada loja pesa igual. 'within_demeanado' subtrai a "
        "média da loja de cada série e correlaciona tudo junto — lojas com mais "
        "variação pesam mais. Mesma conclusão, números diferentes; os dois estão aqui "
        "para que quem recomputar encontre o seu."
    )
    return saida


def _motivo_proxy_de_qualidade(df: pd.DataFrame) -> dict:
    g = df.groupby("loja")["aluguel_m2"]
    entre = float(g.mean().std(ddof=1))
    dentro = float(g.std(ddof=1).mean())

    # Share of total variation that lives between stores rather than within it.
    # This has to be a sum-of-squares decomposition (SS_total = SS_between +
    # SS_within). Dividing the variance of the store means by the variance of
    # the pooled column instead compares two differently normalised quantities
    # and can exceed 100%.
    media_geral = float(df["aluguel_m2"].mean())
    medias = g.mean()
    tamanhos = g.size()
    ss_entre = float((tamanhos * (medias - media_geral) ** 2).sum())
    ss_total = float(((df["aluguel_m2"] - media_geral) ** 2).sum())
    return {
        "motivo": "proxy de qualidade de loja",
        "sigma_entre_lojas": round(entre, 4),
        "sigma_dentro_da_loja": round(dentro, 4),
        "razao": round(entre / dentro, 2),
        "share_variancia_entre_lojas": round(ss_entre / ss_total, 4),
        "share_variancia_nota": "SS_entre / SS_total, decomposição soma de quadrados",
        "leitura": (
            f"o aluguel varia {entre / dentro:.1f}x mais entre lojas do que dentro da "
            "loja. É um atributo de loja: identifica qual loja é, não o que ela poderia "
            "fazer diferente. A correlação agrupada com vendas mede 'lojas caras vendem "
            "mais', que é seleção, não efeito."
        ),
    }


def _motivo_causalidade_inversa(df: pd.DataFrame) -> dict:
    pct = (
        df.groupby("loja")["aluguel_m2"].sum()
        / df.groupby("loja")["vendas_m2"].sum()
        * 100
    ).sort_values()
    # If rent were a fixed percentage of sales, the ratio would be flat within
    # a store across months. How flat is it, actually?
    razao_mensal = df["aluguel_m2"] / df["vendas_m2"]
    cv_dentro = float(
        df.assign(r=razao_mensal)
        .groupby("loja")["r"]
        .apply(lambda s: s.std(ddof=1) / s.mean())
        .mean()
    )
    # Two aggregates that both get called "rent is X% of sales". They differ,
    # so both are published with the estimator named — see CONTRATO-ISSUES #8b.
    media_simples = float(pct.mean())
    agregado = float(
        df["aluguel_m2"].sum() / df["vendas_m2"].sum() * 100
    )

    return {
        "motivo": "causalidade inversa (aluguel percentual)",
        "aluguel_pct_vendas_por_loja": {k: round(float(v), 4) for k, v in pct.items()},
        "faixa_pct": [round(float(pct.min()), 4), round(float(pct.max()), 4)],
        "media_simples_das_lojas_pct": round(media_simples, 4),
        "agregado_soma_aluguel_sobre_soma_vendas_pct": round(agregado, 4),
        "estimador_nota": (
            "'media_simples_das_lojas_pct' é a média das 10 razões por loja, cada loja "
            "pesando igual. 'agregado' soma R$/m² de aluguel e de vendas antes de "
            "dividir, o que pesa cada loja pelo seu volume por m² — e, sem a área (GLA), "
            "nenhum dos dois é a fração de aluguel do shopping em R$. Cite sempre a "
            # A faixa sai do dado, não da frase: estava fixa em "7.25%–10.10%", que são
            # os valores da base do empregador, enquanto `faixa_pct` no mesmo objeto
            # trazia os do sintético.
            f"faixa {pct.min():.2f}%–{pct.max():.2f}% com o estimador ao lado."
        ),
        "cv_medio_da_razao_dentro_da_loja": round(cv_dentro, 4),
        "leitura": (
            f"o aluguel roda entre {pct.min():.2f}% e {pct.max():.2f}% das vendas — é "
            "aluguel percentual. O aluguel segue as vendas por contrato, então "
            "'aluguel alto causa vendas altas' inverte a seta. Regredir vendas em "
            "aluguel aqui é regredir vendas em uma fração das próprias vendas."
        ),
    }


def _motivo_artefato_de_calendario(df: pd.DataFrame) -> dict:
    idx = df.groupby("mes_num")["aluguel_m2"].mean()
    idx = idx / idx.mean()
    h1 = float(idx.loc[1:6].mean())
    h2 = float(idx.loc[7:12].mean())
    degrau = (h2 / h1 - 1) * 100

    # The step is what is left of the within-store rent~sales correlation.
    # Remove the semester mean as well as the store mean and see what survives.
    d = df.copy()
    d["semestre"] = np.where(d["mes_num"] <= 6, 1, 2)
    for col in ("vendas_m2", "aluguel_m2"):
        d[f"{col}_res"] = d.groupby(["loja", "semestre"])[col].transform(
            lambda s: s - s.mean()
        )
    corr_sem_degrau = float(d["vendas_m2_res"].corr(d["aluguel_m2_res"]))
    corr_within = _corr_within_demeanado(df, "vendas_m2", "aluguel_m2")

    return {
        "motivo": "artefato de calendário (reajuste contratual em julho)",
        "indice_aluguel_por_mes": {
            str(int(m)): round(float(v), 4) for m, v in idx.items()
        },
        "h1_indice": round(h1, 4),
        "h2_indice": round(h2, 4),
        "degrau_pct": round(float(degrau), 4),
        "corr_within_demeanado": round(corr_within, 4),
        "corr_within_removendo_o_semestre": round(corr_sem_degrau, 4),
        "leitura": (
            f"o aluguel dá um degrau único de +{degrau:.2f}% em julho e fica plano dos "
            "dois lados — é reajuste contratual, não resposta a nada. Como o segundo "
            "semestre também é o mais forte em vendas, o degrau produz correlação "
            "sozinho. Tirando a média por loja E por semestre, a correlação within cai "
            f"de {corr_within:.3f} para {corr_sem_degrau:.3f}: o que restava era o "
            "calendário."
        ),
    }


def diagnosticar_aluguel(df: pd.DataFrame) -> dict:
    return {
        "pergunta": "o aluguel pode ser usado como alavanca para aumentar as vendas?",
        "resposta": "não, e por três motivos independentes",
        "motivos": [
            _motivo_proxy_de_qualidade(df),
            _motivo_causalidade_inversa(df),
            _motivo_artefato_de_calendario(df),
        ],
        "correlacoes": correlacoes(df),
        "conclusao": (
            "Os três motivos são independentes: mesmo que um caísse, os outros dois "
            "seguem de pé. O aluguel entra no PC1 agrupado porque marca qualidade de "
            "loja; ele não é um botão que a operação possa girar para vender mais. O "
            "botão que existe nesses dados é o fluxo."
        ),
    }
