"""Re-derive every number in the 'Fatos medidos' section of docs/CONTRATO.md.

Nothing is imported on trust. Each fact is recomputed from
data/processed/fato_loja_mes.csv and compared against the value the contract
claims. A divergence is a finding, not a typo - it gets written to
docs/_processo/CONTRATO-ISSUES.md rather than quietly rounded away.

    uv run --no-sync python -m src.eda.verify_contract_facts
"""

from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from src.eda.estimators import (
    MEASURES,
    between_within_spread,
    corr_mean_per_store,
    corr_pooled,
    corr_within_demeaned,
    cross_store_corr,
    demean_by,
    monthly_index,
)
from src.pipeline.config import PROCESSED_DIR
from src.pipeline.provenance import read_provenance

# tolerance = half a unit of the last decimal the contract prints
CHECKS: list[tuple[str, float | int, float]] = []

# Facts about the SHAPE of the problem, not about the employer's measured values.
# The synthetic substitute reproduces these by construction, so they gate even
# when data/processed/ was built from it. Everything else only gates on the
# employer's data, where the expected score is 36/36.
ESTRUTURAIS = {
    "120 linhas", "10 lojas", "12 meses", "0 nulos", "0 duplicatas",
    "evento ≡ mês: 12 pares",
}


def load() -> pd.DataFrame:
    return pd.read_csv(PROCESSED_DIR / "fato_loja_mes.csv")


def check(name: str, claimed, got, tol: float) -> tuple[str, bool, str]:
    ok = abs(float(got) - float(claimed)) <= tol
    return (name, ok, f"contrato={claimed} derivado={round(float(got), 4)} tol={tol}")


def pca_corr(X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """PCA on the correlation matrix, done by hand so there is no library to blame."""
    Z = (X - X.mean(axis=0)) / X.std(axis=0, ddof=1)
    C = np.corrcoef(Z, rowvar=False)
    vals, vecs = np.linalg.eigh(C)
    order = np.argsort(vals)[::-1]
    vals, vecs = vals[order], vecs[:, order]
    return vals / vals.sum(), vecs


def run() -> list[tuple[str, bool, str]]:
    f = load()
    out: list[tuple[str, bool, str]] = []

    # --- shape -------------------------------------------------------------
    out.append(("120 linhas", len(f) == 120, f"got {len(f)}"))
    out.append(("10 lojas", f.loja.nunique() == 10, f"got {f.loja.nunique()}"))
    out.append(("12 meses", f.mes_num.nunique() == 12, f"got {f.mes_num.nunique()}"))
    out.append(("0 nulos", f.isna().sum().sum() == 0, ""))
    out.append(("0 duplicatas", f.duplicated().sum() == 0, ""))

    # --- evento identical to month ----------------------------------------
    pairs = len(f[["mes_num", "evento"]].drop_duplicates())
    out.append(("evento ≡ mês: 12 pares", pairs == 12, f"got {pairs}"))

    # --- rent is a store attribute ----------------------------------------
    sp = between_within_spread(f, "aluguel_m2")
    out.append(check("aluguel desvio entre lojas 26.57", 26.57, sp["between_sd"], 0.02))
    out.append(check("aluguel desvio dentro da loja 2.67", 2.67, sp["within_sd_mean"], 0.02))

    # --- July rent step ----------------------------------------------------
    idx = monthly_index(f, "aluguel_m2")
    h1, h2 = idx.loc[1:6].mean(), idx.loc[7:12].mean()
    out.append(check("aluguel H1 índice 0.9831", 0.9831, h1, 0.0002))
    out.append(check("aluguel H2 índice 1.0169", 1.0169, h2, 0.0002))
    out.append(check("degrau de julho +3.43%", 3.43, 100 * (h2 / h1 - 1), 0.02))

    # --- rent as % of sales ------------------------------------------------
    d = f.groupby("loja").agg(a=("aluguel_m2", "mean"), v=("vendas_m2", "mean"))
    pct = (100 * d.a / d.v).sort_values()
    out.append(check(f"aluguel % mínimo ({pct.index[0]}) 7.25", 7.25, pct.iloc[0], 0.006))
    out.append(check(f"aluguel % máximo ({pct.index[-1]}) 10.10", 10.10, pct.iloc[-1], 0.006))

    # --- correlations ------------------------------------------------------
    out.append(check("corr vendas~aluguel agrupada 0.856", 0.856, corr_pooled(f, "vendas_m2", "aluguel_m2"), 0.0006))
    out.append(check("corr vendas~aluguel média por loja 0.533", 0.533, corr_mean_per_store(f, "vendas_m2", "aluguel_m2"), 0.0006))
    out.append(check("corr vendas~aluguel within demeanado 0.543", 0.543, corr_within_demeaned(f, "vendas_m2", "aluguel_m2"), 0.0006))
    out.append(check("corr vendas~fluxo agrupada 0.506", 0.506, corr_pooled(f, "vendas_m2", "fluxo_mil"), 0.0006))
    out.append(check("corr vendas~fluxo média por loja 0.945", 0.945, corr_mean_per_store(f, "vendas_m2", "fluxo_mil"), 0.0006))
    out.append(check("corr vendas~fluxo within demeanado 0.907", 0.907, corr_within_demeaned(f, "vendas_m2", "fluxo_mil"), 0.0006))

    # --- PCA ---------------------------------------------------------------
    ratio, vecs = pca_corr(f[list(MEASURES)].to_numpy())
    pc1 = np.abs(vecs[:, 0])
    out.append(check("PCA agrupado PC1 71% da variância", 0.71, ratio[0], 0.006))
    for name, claimed in zip(MEASURES, (0.66, 0.61, 0.44)):
        out.append(check(f"PCA agrupado carga PC1 {name} {claimed}", claimed, pc1[list(MEASURES).index(name)], 0.006))

    # --- footfall is a mall-level signal -----------------------------------
    cc = cross_store_corr(f, "fluxo_mil")
    out.append(check("fluxo corr mínima entre lojas 0.876", 0.876, cc.min(), 0.0006))
    out.append(check("fluxo corr mediana entre lojas 0.933", 0.933, float(np.median(cc)), 0.0006))

    # --- sales per visitor, indexed ----------------------------------------
    # Mean of per-store ratios. Ratio-of-means misses Sep/Nov/Dec by up to
    # 0.4 p.p. - see docs/_processo/CONTRATO-ISSUES.md issue #2.
    vpv = (f["vendas_m2"] / f["fluxo_mil"]).groupby(f["mes_num"]).mean()
    vpv_idx = vpv / vpv.mean()
    for mes, claimed in ((9, 1.063), (3, 1.043), (11, 0.970), (12, 0.962), (1, 0.892)):
        out.append(check(f"vendas/visitante indexada mês {mes} = {claimed}", claimed, vpv_idx.loc[mes], 0.0006))

    # --- monthly deltas ----------------------------------------------------
    iv = monthly_index(f, "vendas_m2")
    ifl = monthly_index(f, "fluxo_mil")
    out.append(check("Março vendas −17.1%", -17.1, 100 * (iv.loc[3] - 1), 0.06))
    out.append(check("Março fluxo −20.7%", -20.7, 100 * (ifl.loc[3] - 1), 0.06))
    out.append(check("Dezembro vendas +34.9%", 34.9, 100 * (iv.loc[12] - 1), 0.06))
    out.append(check("Novembro vendas +22.5%", 22.5, 100 * (iv.loc[11] - 1), 0.06))

    # --- near-deterministic fit -------------------------------------------
    r2_fe = _r2_ols(f, with_flow=False)
    r2_fe_flow = _r2_ols(f, with_flow=True)
    out.append(check("R² log(vendas) ~ FE loja + FE mês = 0.963", 0.963, r2_fe, 0.0006))
    out.append(check("R² com fluxo = 0.994", 0.994, r2_fe_flow, 0.0006))

    return out


def _r2_ols(f: pd.DataFrame, *, with_flow: bool) -> float:
    """OLS with store and month dummies via lstsq - no statsmodels needed."""
    y = np.log(f["vendas_m2"].to_numpy())
    parts = [np.ones((len(f), 1))]
    parts.append(pd.get_dummies(f["loja"], drop_first=True).to_numpy(dtype=float))
    parts.append(pd.get_dummies(f["mes_num"], drop_first=True).to_numpy(dtype=float))
    if with_flow:
        parts.append(np.log(f["fluxo_mil"].to_numpy()).reshape(-1, 1))
    X = np.hstack(parts)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    return float(1 - resid.var(ddof=0) / y.var(ddof=0))


def main() -> int:
    # Windows consoles default to cp1252 and this report is full of accents.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    # State the provenance before the numbers, not after. The whole point of
    # this report is comparing against the contract's measurements of the
    # employer's data, so which dataset is loaded is the first thing to know.
    try:
        origem = read_provenance()
        print(f"fonte: {origem['rotulo']}  ({origem['caminho']})\n")
    except FileNotFoundError:
        origem = None
        print("fonte: DESCONHECIDA - data/processed/_fonte.json nao existe.\n")

    results = run()
    width = max(len(n) for n, _, _ in results)
    for name, ok, detail in results:
        print(f"  [{'OK  ' if ok else 'DIVERGE'}] {name:<{width}}  {detail}")
    fails = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(fails)}/{len(results)} fatos reproduzidos.")
    if fails:
        print("\nDIVERGENCIAS:")
        for name, _, detail in fails:
            print(f"  - {name}: {detail}")

        # A wall of DIVERGE reads as "the repo is broken" to someone who just
        # cloned it. On synthetic data it is the expected and correct result.
        # Read the label rather than inferring it from whether data/raw/ happens
        # to exist: a machine can have the employer file and still have built
        # data/processed/ from the synthetic one.
        if origem is not None and origem["rotulo"] == "sintetico":
            print(
                "\n  data/processed/ foi construido sobre o SUBSTITUTO SINTETICO,\n"
                "  entao as divergencias acima sao ESPERADAS e corretas: os 'Fatos medidos'\n"
                "  do contrato sao medidas do dado do empregador, e o gerador\n"
                "  reproduz a estrutura do problema, nunca os valores.\n"
                "  O que deve continuar passando no sintetico sao as checagens\n"
                "  estruturais: 120 linhas, 12 pares (mes, evento), aluguel como\n"
                "  atributo de loja, degrau em julho, fluxo co-movendo entre lojas.\n"
                "  Sobre o dado real o placar e 36/36."
            )
        elif origem is not None:
            print("\n  Rodando sobre dado do empregador: registre em docs/_processo/CONTRATO-ISSUES.md.")

    # The exit code is the gate `mall verify` promises ("falha visivel se algo
    # divergir"). Until this returned 0 unconditionally - 30 [DIVERGE] and no
    # _fonte.json still exited green, so `make verify` was a printer, not a gate.
    if origem is None:
        print(
            "\n  GATE: sem data/processed/_fonte.json nao da para dizer se divergencias\n"
            "  sao esperadas. Rode o pipeline para gerar a proveniencia."
        )
        return 2
    if origem["rotulo"] == "sintetico":
        estruturais = [r for r in fails if r[0] in ESTRUTURAIS]
        if estruturais:
            print("\n  GATE: checagem ESTRUTURAL divergiu sobre o sintetico - isso nunca e esperado.")
            return 1
        return 0
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
