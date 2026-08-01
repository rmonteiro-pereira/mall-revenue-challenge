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
