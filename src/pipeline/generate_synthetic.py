"""Generate a synthetic stand-in for the employer dataset.

WHY THIS EXISTS
---------------
`data/raw/base_shopping.csv` is the employer's data. It is gitignored and stays
that way. Without a substitute, the public repository is a pipeline nobody can
run - the reader has to take every number on trust. This module produces a file
with the *same schema and the same qualitative structure*, so `make all` works
end to end on a clean clone and every claim in the README is checkable.

WHAT IS PRESERVED (structure, deliberately)
-------------------------------------------
1. 10 stores x 12 months, same column names, same `;` / UTF-8-BOM dialect.
2. Store levels differ by ~2.5x - the panel is dominated by "which store".
3. Seasonality peaks in Nov/Dec, troughs in March, the only month with no event.
4. Footfall is a mall-wide signal scaled per store, so stores co-move strongly.
5. Rent is near-constant within a store, with a contractual step in July.
6. `evento` is a deterministic function of the month - the same perfect
   confounding as the real data. Removing it would make the synthetic version
   *easier* than reality and quietly invalidate the model card.
7. Sales are generated FROM footfall with a fixed elasticity, so the
   sales~footfall relationship is real and not an artefact of shared seasonality.
8. Store size and footfall level are only weakly related, so pooled
   corr(sales, footfall) stays weak while the within-store correlation is very
   strong. This is the Simpson's paradox the whole EDA turns on, and it is the
   property most easily lost - see the note in `_store_levels`.

WHAT IS NOT PRESERVED (on purpose)
----------------------------------
The actual numbers. Store levels are a smooth geometric ramp and the seasonal
indices are round, hand-chosen values - both obviously authored rather than
measured. This file must not become a lossy transcription of employer data
wearing a different name: it reproduces the *shape* of the problem, not the
values. Expect the derived statistics to land near the real ones, never on them.

The 10 store names ARE reused. They are generic Portuguese retail names and
carry nothing confidential, and keeping them means `config/store_areas.json` and
every downstream artefact still joins on the public dataset.

Deterministic: same seed, byte-identical output.

    uv run --no-sync python -m src.pipeline.generate_synthetic
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.pipeline.config import (
    MONTH_TO_EVENT,
    MONTHS,
    RAW_COLUMNS,
    RAW_ENCODING,
    RAW_SEP,
    STORES,
    SYNTHETIC_FILE,
)

SEED = 20260731

# Sales seasonality, indexed to an annual mean of exactly 1.0.
# Nov/Dec peak, March trough. Round numbers: authored, not measured.
SALES_INDEX: dict[int, float] = {
    1: 0.85, 2: 0.88, 3: 0.82, 4: 0.93, 5: 1.02, 6: 0.97,
    7: 0.93, 8: 0.95, 9: 1.08, 10: 1.00, 11: 1.22, 12: 1.35,
}
# Footfall seasonality, also mean 1.0. Swings HARDER than sales - that is the
# "events bring people, not ticket" property: months with big footfall gains
# show slightly lower sales per visitor.
FLOW_INDEX: dict[int, float] = {
    1: 0.93, 2: 0.90, 3: 0.80, 4: 0.92, 5: 0.99, 6: 0.95,
    7: 0.91, 8: 0.92, 9: 1.03, 10: 1.01, 11: 1.24, 12: 1.40,
}

ELASTICITY = 0.93          # d log(sales) / d log(footfall), within store
RENT_STEP_MONTH = 7        # contractual reajustment
RENT_STEP = 0.034          # +3.4%
SD_FLOW = 0.055            # idiosyncratic footfall noise (log scale)
SD_SALES = 0.025           # residual sales noise (log scale)
SD_RENT = 0.004            # rent is nearly deterministic within a store


def _store_levels() -> pd.DataFrame:
    """Ten distinct store profiles on a geometric ramp.

    Rent as a share of sales is assigned on a fixed permutation rather than in
    size order: in the real panel the largest store has the *lowest* rent share,
    so making share track size would remove a relationship the analysis relies
    on.
    """
    n = len(STORES)
    sales_base = 1000.0 * np.power(1.11, np.arange(n))        # 1000 -> ~2558

    # Footfall levels are the same ramp, but PERMUTED so they do not track store
    # size. This is the single most important structural property of the panel
    # and the easiest to lose: in the real data a jeweller sells a lot per square
    # metre with few visitors while a food court sells less per square metre with
    # many, so sales/m2 and footfall are only weakly related ACROSS stores even
    # though they move together tightly WITHIN one.
    #
    # That gap is what makes pooled corr(sales, footfall) weak while the
    # within-store correlation is very strong - the Simpson's paradox that the
    # EDA is built on. With flow_base ramping alongside sales_base the pooled
    # correlation came out at 0.97 instead of ~0.5, and the paradox disappeared
    # from the synthetic dataset entirely.
    flow_ramp = 5.0 * np.power(1.08, np.arange(n))            # 5.0 -> ~9.99
    flow_permutation = [5, 8, 1, 2, 4, 3, 0, 9, 7, 6]         # modest positive assoc., not monotonic
    flow_base = flow_ramp[flow_permutation]

    # Descending: the biggest store pays the smallest share of its sales in
    # rent. That is the real pattern, and it also keeps the spread of rent
    # levels narrower than the spread of sales levels, as observed.
    rent_share = np.linspace(0.101, 0.072, n)                 # 10.1% -> 7.2%
    permutation = [0, 2, 1, 4, 3, 5, 7, 6, 9, 8]              # local swaps: not perfectly monotonic
    rent_share = rent_share[permutation]

    return pd.DataFrame(
        {
            "loja": list(STORES),
            "sales_base": sales_base,
            "flow_base": flow_base,
            "rent_base": sales_base * rent_share,
        }
    )


def generate(seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    levels = _store_levels()

    rows = []
    for _, s in levels.iterrows():
        for mes_num, mes_nome in enumerate(MONTHS, start=1):
            # --- footfall: mall-wide signal, scaled by store, small noise ----
            flow = (
                s.flow_base
                * FLOW_INDEX[mes_num]
                * np.exp(rng.normal(0.0, SD_FLOW))
            )

            # --- sales: driven BY footfall at a fixed elasticity -------------
            # The month term is whatever is left once the footfall channel is
            # accounted for, so the marginal sales seasonality still comes out
            # as SALES_INDEX while the within-store elasticity is exactly
            # ELASTICITY. This is what makes "footfall explains sales" true in
            # the synthetic data rather than a coincidence of shared shape.
            month_ticket = np.log(SALES_INDEX[mes_num]) - ELASTICITY * np.log(
                FLOW_INDEX[mes_num]
            )
            log_sales = (
                np.log(s.sales_base)
                + ELASTICITY * np.log(flow / s.flow_base)
                + month_ticket
                + rng.normal(0.0, SD_SALES)
            )
            sales = np.exp(log_sales)

            # --- rent: a store attribute with a July step -------------------
            rent = (
                s.rent_base
                * (1.0 + RENT_STEP * (mes_num >= RENT_STEP_MONTH))
                * np.exp(rng.normal(0.0, SD_RENT))
            )

            rows.append(
                {
                    "mes_nome": mes_nome,
                    "loja": s.loja,
                    "vendas_m2": round(sales, 2),
                    "aluguel_m2": round(rent, 2),
                    "fluxo_mil": round(flow, 2),
                    "evento": MONTH_TO_EVENT[mes_nome],
                }
            )

    return pd.DataFrame(rows)


def write(df: pd.DataFrame, path: Path = SYNTHETIC_FILE) -> Path:
    """Write in the RAW dialect, so the pipeline reads it with the same code."""
    inverse = {v: k for k, v in RAW_COLUMNS.items()}
    out = df.rename(columns=inverse)[list(RAW_COLUMNS)]
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False, sep=RAW_SEP, encoding=RAW_ENCODING, lineterminator="\n")
    return path


def describe(df: pd.DataFrame) -> str:
    """Report the structural properties, so 'same structure' is checkable."""
    g = df.groupby("loja")
    between = g["aluguel_m2"].mean().std(ddof=1)
    within = g["aluguel_m2"].std(ddof=1).mean()

    idx_rent = df.groupby("mes_nome")["aluguel_m2"].mean()
    idx_rent = idx_rent.reindex(list(MONTHS)) / idx_rent.mean()
    h1, h2 = idx_rent.iloc[:6].mean(), idx_rent.iloc[6:].mean()

    piv = df.pivot(index="mes_nome", columns="loja", values="fluxo_mil")
    cc = piv.corr().values
    cc = cc[np.triu_indices_from(cc, k=1)]

    dv = df["vendas_m2"] - g["vendas_m2"].transform("mean")
    df_ = df["fluxo_mil"] - g["fluxo_mil"].transform("mean")

    share = 100 * g["aluguel_m2"].mean() / g["vendas_m2"].mean()
    sales_m = df.groupby("mes_nome")["vendas_m2"].mean().reindex(list(MONTHS))
    sales_idx = sales_m / sales_m.mean()

    lines = [
        "Propriedades estruturais do dado sintetico",
        "(devem ficar PROXIMAS das do dado real, nunca iguais)",
        "",
        f"  linhas                              {len(df)}",
        f"  lojas x meses                       {df.loja.nunique()} x {df.mes_nome.nunique()}",
        f"  nulos                               {int(df.isna().sum().sum())}",
        f"  pares (mes, evento) distintos       {len(df[['mes_nome', 'evento']].drop_duplicates())}  (12 = confundimento preservado)",
        "",
        f"  aluguel: desvio entre lojas         {between:6.2f}",
        f"  aluguel: desvio dentro da loja      {within:6.2f}   (razao {between / within:.1f}x -> atributo de loja)",
        f"  degrau de julho                     {100 * (h2 / h1 - 1):+.2f}%",
        f"  aluguel % das vendas                {share.min():.2f}% a {share.max():.2f}%",
        "",
        f"  fluxo: corr minima entre lojas      {cc.min():.3f}",
        f"  fluxo: corr mediana entre lojas     {np.median(cc):.3f}   (sinal do shopping)",
        "",
        f"  corr vendas~fluxo AGRUPADA          {df['vendas_m2'].corr(df['fluxo_mil']):.3f}   <- tem de ser FRACA",
        f"  corr vendas~fluxo within            {dv.corr(df_):.3f}   <- tem de ser FORTE",
        f"  corr entre lojas (vendas, fluxo)    {g['vendas_m2'].mean().corr(g['fluxo_mil'].mean()):+.3f}",
        "     as duas linhas acima sao o paradoxo de Simpson do dataset.",
        "     Se a agrupada subir para perto da within, o gerador perdeu",
        "     a propriedade central e a EDA deixa de fazer sentido nele.",
        "",
        f"  pico de vendas                      {sales_idx.idxmax()} ({sales_idx.max():.3f})",
        f"  vale de vendas                      {sales_idx.idxmin()} ({sales_idx.min():.3f})",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="src.pipeline.generate_synthetic", description=__doc__)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--out", type=Path, default=SYNTHETIC_FILE)
    args = parser.parse_args(argv)

    df = generate(args.seed)
    path = write(df, args.out)
    print(describe(df))
    print(f"\nescrito: {path}")
    print("\nPara rodar o pipeline em cima dele:")
    print("  uv run --no-sync python -m src.pipeline --source synthetic")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
