"""Estimators used across the EDA.

Panel data with 10 stores x 12 months gives more than one defensible answer to
"the correlation between sales and rent". These functions name each one so a
number can always be traced back to a definition instead of to a habit.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

MEASURES = ("vendas_m2", "aluguel_m2", "fluxo_mil")


def demean_by(df: pd.DataFrame, cols, group: str = "loja") -> pd.DataFrame:
    """Subtract the store mean - the 'within' transform."""
    return df[cols] - df.groupby(group)[cols].transform("mean")


def corr_pooled(df: pd.DataFrame, x: str, y: str) -> float:
    """Ignores the panel structure. Dominated by between-store differences."""
    return float(df[x].corr(df[y]))


def corr_mean_per_store(df: pd.DataFrame, x: str, y: str, group: str = "loja") -> float:
    """Correlation inside each store, then averaged. Equal weight per store."""
    per = df.groupby(group).apply(
        lambda g: g[x].corr(g[y]), include_groups=False
    )
    return float(per.mean())


def corr_within_demeaned(df: pd.DataFrame, x: str, y: str, group: str = "loja") -> float:
    """Correlation of the store-demeaned series. Pools the within variation."""
    d = demean_by(df, [x, y], group)
    return float(d[x].corr(d[y]))


def between_within_spread(df: pd.DataFrame, col: str, group: str = "loja") -> dict:
    """How much of a column's variation is 'which store' vs 'which month'."""
    store_means = df.groupby(group)[col].mean()
    within_sds = df.groupby(group)[col].std(ddof=1)
    return {
        "between_sd": float(store_means.std(ddof=1)),
        "within_sd_mean": float(within_sds.mean()),
        "ratio": float(store_means.std(ddof=1) / within_sds.mean()),
    }


def monthly_index(df: pd.DataFrame, col: str) -> pd.Series:
    """Monthly mean normalised by the annual mean of the monthly means."""
    m = df.groupby("mes_num")[col].mean()
    return m / m.mean()


def cross_store_corr(df: pd.DataFrame, col: str) -> np.ndarray:
    """Off-diagonal store-vs-store correlations of the 12-month series."""
    piv = df.pivot(index="mes_num", columns="loja", values=col)
    c = piv.corr().values
    return c[np.triu_indices_from(c, k=1)]
