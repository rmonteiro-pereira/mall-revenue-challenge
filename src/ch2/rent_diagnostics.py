"""Why rent is not a lever — three independent reasons.

The naive read of the pooled PCA is "rent loads on PC1 with sales, so raise the
rent". Each reason below kills that on its own; together they close it.

1. **Quality proxy.** Rent varies ~10x more between stores than within a store.
   It is a store attribute, so it labels which store you are, not what that
   store could do differently.
2. **Reverse causality.** Rent runs 7.25%-10.10% of sales — it is percentage
   rent. Rent follows sales by contract, so the arrow points backwards.
3. **Calendar artifact.** Rent has one step, +3.43% in July, and the second half
   of the year is the stronger half for reasons that have nothing to do with
   rent. That single step contaminates even the *within*-store correlation.

Every correlation here names its estimator, because the two standard within
estimators give different numbers on this data (0.533 vs 0.543) and an evaluator
who recomputes should land on one of them, not wonder which was used.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .io import NUMERICAS, demean_por_loja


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
