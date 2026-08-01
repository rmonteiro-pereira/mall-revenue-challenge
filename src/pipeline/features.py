"""Step 4 - build the two derived tables from the fact table.

Definitions are stated here once and referenced by docs/DICIONARIO-DADOS.md so
CH-2/CH-3/CH-4 never have to guess what a column means.
"""

from __future__ import annotations

import pandas as pd

from src.pipeline.config import (
    MONTH_TO_EVENT,
    ROUND_DERIVED,
    SCHEMA_DIM_LOJA,
    SCHEMA_SERIE_MENSAL,
)


def build_dim_loja(fato: pd.DataFrame) -> pd.DataFrame:
    """Store-level attributes: the 12-month mean of each measure.

    `aluguel_pct_vendas` is in PERCENT units (7.25 means 7.25% of sales), and is
    a ratio of means over the year - not the mean of monthly ratios. The two
    differ by less than 0.01 p.p. here, but the definition is pinned so nobody
    reproduces a slightly different number.
    """
    g = fato.groupby("loja", observed=True)
    dim = g.agg(
        aluguel_m2_medio=("aluguel_m2", "mean"),
        vendas_m2_media=("vendas_m2", "mean"),
        fluxo_mil_medio=("fluxo_mil", "mean"),
    ).reset_index()

    dim["aluguel_pct_vendas"] = 100.0 * dim["aluguel_m2_medio"] / dim["vendas_m2_media"]

    for col in SCHEMA_DIM_LOJA[1:]:
        dim[col] = dim[col].round(ROUND_DERIVED)

    dim = dim.sort_values("loja", kind="stable").reset_index(drop=True)
    return dim[list(SCHEMA_DIM_LOJA)]


def build_serie_mensal(fato: pd.DataFrame) -> pd.DataFrame:
    """Mall-level monthly series, ordered by mes_num.

    - `vendas_por_visitante` is the MEAN OF PER-STORE RATIOS, not the ratio of
      the two columns next to it. Each store's sales/footfall is computed first,
      then averaged with equal weight per store. Ratio-of-means would weight the
      big stores more and shifts the seasonal read by up to 0.4 p.p. - enough to
      change which month looks like the best ticket month. See
      docs/_processo/CONTRATO-ISSUES.md issue #2.
      It is a unit-free proxy for ticket size, NOT revenue per visitor in R$:
      the numerator is per square metre and the denominator is in thousands.
    - `indice_vendas` / `indice_fluxo` are normalised by the annual mean of the
      monthly means, so 1.0 = the year's average month.
    """
    g = fato.groupby(["mes_num", "mes_nome"], observed=True)
    serie = g.agg(
        vendas_m2_media=("vendas_m2", "mean"),
        fluxo_mil_medio=("fluxo_mil", "mean"),
    ).reset_index()

    serie["evento"] = serie["mes_nome"].map(MONTH_TO_EVENT)
    if serie["evento"].isna().any():
        # Fall back to the label carried in the data rather than the config map.
        observed = (
            fato[["mes_num", "evento"]].drop_duplicates().set_index("mes_num")["evento"]
        )
        serie["evento"] = serie["evento"].fillna(serie["mes_num"].map(observed))

    per_store_ratio = fato["vendas_m2"] / fato["fluxo_mil"]
    serie["vendas_por_visitante"] = serie["mes_num"].map(
        per_store_ratio.groupby(fato["mes_num"]).mean()
    )
    serie["indice_vendas"] = serie["vendas_m2_media"] / serie["vendas_m2_media"].mean()
    serie["indice_fluxo"] = serie["fluxo_mil_medio"] / serie["fluxo_mil_medio"].mean()

    for col in (
        "vendas_m2_media",
        "fluxo_mil_medio",
        "vendas_por_visitante",
        "indice_vendas",
        "indice_fluxo",
    ):
        serie[col] = serie[col].round(ROUND_DERIVED)

    serie = serie.sort_values("mes_num", kind="stable").reset_index(drop=True)
    return serie[list(SCHEMA_SERIE_MENSAL)]
