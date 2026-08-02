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
8. Nine stores sell roughly the same amount per visitor, and ONE sells far more
   per visitor with the fewest visitors of the mall. That single high-ticket,
   low-traffic store is what drags pooled corr(sales, footfall) down to ~0.5
   while the within-store correlation stays above 0.9 - the Simpson's paradox
   the whole EDA turns on, and the property most easily lost. See
   `_profile_levels`.
9. Which named store gets which level is a permutation DERIVED FROM THE SEED and
   rejected if it comes out anywhere near alphabetical. See `_store_order`.
10. `check_structure` re-measures 1-9 on the generated frame and raises. These
    properties have already been lost silently once; a stand-in that loses the
    structure without saying so is worse than no stand-in.

WHAT IS NOT PRESERVED (on purpose)
----------------------------------
The actual numbers. Store levels are a smooth geometric ramp and the seasonal
indices are round, hand-chosen values - both obviously authored rather than
measured. This file must not become a lossy transcription of employer data
wearing a different name: it reproduces the *shape* of the problem, not the
values. Expect the derived statistics to land near the real ones, never on them.

The IDENTITIES are not preserved either, and that is a hard rule rather than an
accident. The employer's ranking of stores is not written down anywhere in this
file: the levels are built in an anonymous profile space (0 = smallest,
9 = largest, 9 also being the high-ticket outlier) and the profiles are dealt out
to names by `_store_order`. What crosses over is the PROPERTY - "there is a
high-ticket, low-traffic store", "the ranking does not follow the name" - never
which store it is.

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

# The high-ticket, low-traffic profile: it gets the TOP sales level and a
# footfall level below the bottom of everyone else's ramp.
OUTLIER_FLOW_FRACTION = 0.95   # 95% of the smallest ordinary store's footfall

# A permutation of 10 elements has a decent chance of landing close to the
# identity by luck, and "close to the identity" is exactly the artefact being
# removed. Draw until the rank correlation with alphabetical order is small.
# The employer panel sits at |rho| ~= 0.42, so this band is not a stricter
# demand than reality makes.
MAX_ALPHABETICAL_RHO = 0.5


class StructureError(AssertionError):
    """The generated frame lost a structural property it promises to have."""


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    """Rank correlation. Inlined so this module keeps to numpy + pandas."""
    ra = pd.Series(a).rank().to_numpy()
    rb = pd.Series(b).rank().to_numpy()
    return float(np.corrcoef(ra, rb)[0, 1])


def _profile_levels() -> pd.DataFrame:
    """Ten anonymous store PROFILES, ordered 0 = smallest ... 9 = largest.

    No store name appears here on purpose: the employer's ranking must not be
    transcribed into this file under another spelling. Names are attached by
    `_store_order`, which deals these profiles out on a seed-derived permutation.

    Profiles 0..8 are ordinary stores: sales and footfall both ramp, footfall
    slightly slower, so sales per visitor drifts up mildly with size. Their
    footfall order carries two local swaps, because in a real panel the
    association is strong but not perfectly monotonic.

    Profile 9 is the one that makes the dataset interesting: the TOP sales level
    with the LOWEST footfall in the mall - a jeweller, in the real panel's terms.
    It sells about twice as much per visitor as the runner-up.

    WHY THE OUTLIER IS LOAD-BEARING
    -------------------------------
    Without it, sales and footfall ramp together across stores, pooled
    corr(sales, footfall) comes out at 0.97 (measured), and the Simpson's paradox
    the whole EDA is built on is simply absent from the panel. A previous
    version of this function tried to buy the same weakness by shuffling the
    footfall ramp against the sales ramp; that did hold the pooled correlation
    near 0.5, but it produced a mall where nobody had an unusual ticket, and the
    single most informative case in the real data had no counterpart. The
    outlier reproduces both at once, and it is the mechanism the real panel
    actually uses. (An earlier version than that had flow_base ramping alongside
    sales_base: pooled correlation 0.97, paradox gone. `check_structure` exists
    so that failure mode cannot recur quietly.)
    """
    n = len(STORES)
    sales_base = 1000.0 * np.power(1.11, np.arange(n))        # 1000 -> ~2558

    # Ordinary footfall ramp: 9 levels, 5.4 -> ~9.63. Slower than the sales ramp
    # (1.075 vs 1.11), so the bigger ordinary stores earn a little more per
    # visitor - a mild gradient, nothing like the outlier's.
    ordinary = 5.4 * np.power(1.075, np.arange(n - 1))
    swaps = [0, 1, 3, 2, 4, 6, 5, 7, 8]                       # two local swaps
    flow_base = np.empty(n)
    flow_base[: n - 1] = ordinary[swaps]
    flow_base[n - 1] = ordinary[0] * OUTLIER_FLOW_FRACTION    # fewest visitors of all

    # Descending: the biggest store pays the smallest share of its sales in
    # rent. That is the real pattern, and it also keeps the spread of rent
    # levels narrower than the spread of sales levels, as observed.
    rent_share = np.linspace(0.099, 0.072, n)                 # 9.9% -> 7.2%
    permutation = [0, 2, 1, 4, 3, 5, 7, 6, 9, 8]              # local swaps: not perfectly monotonic
    rent_share = rent_share[permutation]

    return pd.DataFrame(
        {
            "sales_base": sales_base,
            "flow_base": flow_base,
            "rent_base": sales_base * rent_share,
        }
    )


def _store_order(seed: int) -> np.ndarray:
    """Which profile each store gets, drawn from the seed.

    Returns an array indexed like `STORES` (which is alphabetical), holding the
    profile index for that store. `order[j] == 9` means the j-th store
    alphabetically is the high-ticket one.

    This exists because the previous version had no permutation at all: profile
    i went to the i-th name in `STORES`, `STORES` is alphabetical, and the
    synthetic panel therefore ranked its stores in perfect alphabetical order -
    Beleza Pura smallest, Tech Center largest. Any reader who noticed would have
    concluded the file was authored rather than generated, and the rank
    correlation of store effects against the employer panel was 0.42 with the
    alphabet explaining the whole gap.

    The fix must not be "hardcode the employer's ranking", which would be
    leaking the data under another name. It is a permutation drawn from the SAME
    seed that drives every other number here, rejected while it correlates with
    the alphabet. Deterministic, documented, and carrying no information about
    the employer's stores.
    """
    rng = np.random.default_rng(seed)
    n = len(STORES)
    alphabetical = np.arange(n)
    for _ in range(1000):
        order = rng.permutation(n)
        if abs(_spearman(alphabetical, order)) <= MAX_ALPHABETICAL_RHO:
            return order
    raise StructureError(  # pragma: no cover - 1000 rejections is impossible
        f"no permutation with |rho| <= {MAX_ALPHABETICAL_RHO} after 1000 draws"
    )


def _store_levels(seed: int) -> pd.DataFrame:
    """Profiles dealt out to store names by the seed-derived permutation."""
    profiles = _profile_levels()
    order = _store_order(seed)
    levels = profiles.iloc[order].reset_index(drop=True)
    levels.insert(0, "loja", list(STORES))
    return levels


def generate(seed: int = SEED) -> pd.DataFrame:
    """Build the panel and refuse to return one that lost its structure.

    There is deliberately no `check=False` escape hatch. A flag that turns the
    gate off is the door the structure walks out of quietly, which is the exact
    failure this function is built to prevent.
    """
    rng = np.random.default_rng(seed)
    levels = _store_levels(seed)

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

    df = pd.DataFrame(rows)
    check_structure(df)
    return df


# ---------------------------------------------------------------------------
# The structural properties, as assertions rather than as hopes.
#
# Every band below is a claim the README, the model card or the EDA already
# makes about this file. They are bands and not point values on purpose: the
# stand-in reproduces the shape of the problem, never the employer's numbers,
# so a tolerance is the honest form of the check. The employer's own value is
# quoted next to each one so the band can be judged rather than trusted.
#
# This block exists because these properties HAVE been lost silently before -
# once the pooled sales~footfall correlation came out at 0.97 and the Simpson's
# paradox was simply gone from the dataset, and once the store ranking came out
# in perfect alphabetical order. Both shipped. Neither made a single thing red.
# ---------------------------------------------------------------------------

POOLED_CORR_RANGE = (0.40, 0.60)      # employer: 0.506
WITHIN_CORR_MIN = 0.90                # employer: 0.907
ELASTICITY_RANGE = (0.88, 0.96)       # employer: 0.930
RENT_BETWEEN_WITHIN_MIN = 5.0         # employer: 9.9x
RENT_SHARE_RANGE = (6.5, 10.6)        # employer: 7.25% .. 10.10%
JULY_STEP_RANGE = (3.2, 3.6)          # employer: +3.43%
FLOW_CROSS_CORR_MIN = 0.80            # employer: 0.876 minimum pair
TICKET_LEAD_MIN = 1.5                 # employer: 494.8 / 247.1 = 2.00x


def _measure(df: pd.DataFrame) -> dict:
    """Everything `check_structure` and `describe` both need, measured once."""
    g = df.groupby("loja")
    means = g[["vendas_m2", "aluguel_m2", "fluxo_mil"]].mean()
    mes_num = df["mes_nome"].map({m: i for i, m in enumerate(MONTHS, start=1)})

    # Within-store (fixed-effects) elasticity: the OLS slope of store-demeaned
    # log(sales) on store-demeaned log(footfall). Done by hand so this module
    # needs no statsmodels.
    ls = np.log(df["vendas_m2"])
    lf = np.log(df["fluxo_mil"])
    ls = ls - ls.groupby(df["loja"]).transform("mean")
    lf = lf - lf.groupby(df["loja"]).transform("mean")

    dv = df["vendas_m2"] - g["vendas_m2"].transform("mean")
    dfl = df["fluxo_mil"] - g["fluxo_mil"].transform("mean")

    idx_rent = df.groupby(mes_num)["aluguel_m2"].mean()
    idx_rent = idx_rent / idx_rent.mean()

    idx_sales = df.groupby(mes_num)["vendas_m2"].mean()
    idx_sales = idx_sales / idx_sales.mean()

    # Mean of per-store ratios, matching src/eda/verify_contract_facts.py.
    vpv = (df["vendas_m2"] / df["fluxo_mil"]).groupby(mes_num).mean()

    piv = df.pivot(index="mes_nome", columns="loja", values="fluxo_mil")
    cc = piv.corr().to_numpy()
    cc = cc[np.triu_indices_from(cc, k=1)]

    ticket = (means["vendas_m2"] / means["fluxo_mil"]).sort_values(ascending=False)
    ranking = means["vendas_m2"].sort_values(ascending=False)

    alphabetical = sorted(means.index)
    sales_rank = means["vendas_m2"].reindex(alphabetical).rank().to_numpy()

    return {
        "means": means,
        "ranking": ranking,
        "ticket": ticket,
        "pooled": float(df["vendas_m2"].corr(df["fluxo_mil"])),
        "within": float(dv.corr(dfl)),
        "between_stores": float(means["vendas_m2"].corr(means["fluxo_mil"])),
        "elasticity": float((ls * lf).sum() / (lf * lf).sum()),
        "rent_between": float(means["aluguel_m2"].std(ddof=1)),
        "rent_within": float(g["aluguel_m2"].std(ddof=1).mean()),
        "rent_share": 100 * means["aluguel_m2"] / means["vendas_m2"],
        "july_step": float(100 * (idx_rent.loc[7:12].mean() / idx_rent.loc[1:6].mean() - 1)),
        "sales_index": idx_sales,
        "vpv_index": vpv / vpv.mean(),
        "flow_cross_corr": cc,
        "alpha_rho": _spearman(np.arange(len(alphabetical)), sales_rank),
        "top_store": ranking.index[0],
        "min_flow_store": means["fluxo_mil"].idxmin(),
        "ticket_lead": float(ticket.iloc[0] / ticket.iloc[1]),
        "n_event_pairs": len(df[["mes_nome", "evento"]].drop_duplicates()),
    }


def check_structure(df: pd.DataFrame, *, m: dict | None = None) -> dict:
    """Re-measure the structural promises. Raise `StructureError` on any miss.

    Returns the measurements so callers do not pay for them twice.
    """
    m = m or _measure(df)
    lo, hi = POOLED_CORR_RANGE
    el_lo, el_hi = ELASTICITY_RANGE
    sh_lo, sh_hi = RENT_SHARE_RANGE
    ju_lo, ju_hi = JULY_STEP_RANGE

    failures: list[str] = []

    def want(ok: bool, message: str) -> None:
        if not ok:
            failures.append(message)

    # --- shape: the same contract src/pipeline/validate.py enforces ---------
    want(len(df) == 120, f"120 linhas: got {len(df)}")
    want(df["loja"].nunique() == 10, f"10 lojas: got {df['loja'].nunique()}")
    want(df["mes_nome"].nunique() == 12, f"12 meses: got {df['mes_nome'].nunique()}")
    want(
        m["n_event_pairs"] == 12,
        f"12 pares (mes, evento) - o confundimento: got {m['n_event_pairs']}",
    )
    for col in ("vendas_m2", "aluguel_m2", "fluxo_mil"):
        finite = bool(np.isfinite(df[col]).all() and df[col].gt(0).all())
        want(finite, f"{col} finito e > 0: min={df[col].min()}")

    # --- the Simpson's paradox, the property most easily lost --------------
    want(
        lo <= m["pooled"] <= hi,
        f"corr vendas~fluxo AGRUPADA fora de [{lo}, {hi}]: {m['pooled']:.3f}. "
        "Se ela subiu para perto da within, os niveis de venda e de fluxo "
        "voltaram a andar juntos entre lojas e o paradoxo de Simpson sumiu do "
        "dataset - e a EDA inteira deixa de fazer sentido sobre ele.",
    )
    want(
        m["within"] >= WITHIN_CORR_MIN,
        f"corr vendas~fluxo WITHIN abaixo de {WITHIN_CORR_MIN}: {m['within']:.3f}. "
        "Sem ela nao ha o outro lado do paradoxo.",
    )

    # --- the high-ticket, low-traffic store --------------------------------
    want(
        m["top_store"] == m["min_flow_store"],
        f"a loja de maior vendas/m2 ({m['top_store']}) nao e a de menor fluxo "
        f"({m['min_flow_store']}). O perfil de alto ticket e baixo trafego e o "
        "caso mais informativo do painel: e ele que torna a dispersao agrupada "
        "enganosa.",
    )
    want(
        m["ticket_lead"] >= TICKET_LEAD_MIN,
        f"a lider vende {m['ticket_lead']:.2f}x por visitante o que a segunda "
        f"vende, abaixo de {TICKET_LEAD_MIN}x. O outlier de ticket ficou fraco "
        "demais para puxar a correlacao agrupada para baixo.",
    )

    # --- the ranking must not follow the name ------------------------------
    want(
        abs(m["alpha_rho"]) <= 0.6,
        f"o ranking de lojas correlaciona {m['alpha_rho']:+.3f} com a ordem "
        "alfabetica. STORES esta em ordem alfabetica; se os niveis voltarem a "
        "ser atribuidos na ordem do indice, a i-esima loja alfabetica recebe o "
        "i-esimo nivel e o ranking sai alfabetico. Ver _store_order.",
    )

    # --- the rest of the structural conclusions ----------------------------
    want(
        el_lo <= m["elasticity"] <= el_hi,
        f"elasticidade within fora de [{el_lo}, {el_hi}]: {m['elasticity']:.3f}",
    )
    ratio = m["rent_between"] / m["rent_within"]
    want(
        ratio >= RENT_BETWEEN_WITHIN_MIN,
        f"aluguel: razao entre/dentro {ratio:.1f}x abaixo de "
        f"{RENT_BETWEEN_WITHIN_MIN}x - deixou de ser atributo de loja",
    )
    want(
        sh_lo <= m["rent_share"].min() and m["rent_share"].max() <= sh_hi,
        f"aluguel % das vendas fora de [{sh_lo}%, {sh_hi}%]: "
        f"{m['rent_share'].min():.2f}% a {m['rent_share'].max():.2f}%",
    )
    want(
        ju_lo <= m["july_step"] <= ju_hi,
        f"degrau contratual de julho fora de [+{ju_lo}%, +{ju_hi}%]: "
        f"{m['july_step']:+.2f}%",
    )
    want(
        m["sales_index"].idxmax() == 12,
        f"pico de vendas no mes {m['sales_index'].idxmax()}, nao em dezembro",
    )
    want(
        m["sales_index"].idxmin() == 3,
        f"vale de vendas no mes {m['sales_index'].idxmin()}, nao em marco",
    )
    for mes in (11, 12):
        want(
            m["vpv_index"].loc[mes] < 1.0,
            f"vendas por visitante indexada no mes {mes} = "
            f"{m['vpv_index'].loc[mes]:.3f} >= 1.0 - os eventos deixaram de "
            "trazer gente em vez de ticket",
        )
    want(
        m["flow_cross_corr"].min() >= FLOW_CROSS_CORR_MIN,
        f"corr minima de fluxo entre lojas {m['flow_cross_corr'].min():.3f} "
        f"abaixo de {FLOW_CROSS_CORR_MIN} - o fluxo deixou de ser sinal do shopping",
    )

    if failures:
        raise StructureError(
            "o dado sintetico gerado perdeu "
            f"{len(failures)} propriedade(s) estrutural(is):\n"
            + "\n".join(f"  - {f}" for f in failures)
            + "\n\nEste arquivo e o unico dado que um clone publico tem. Um "
            "substituto que perde a estrutura sem avisar e pior que nao ter "
            "substituto: a EDA, o model card e o README passam a descrever um "
            "painel que o leitor nao consegue reproduzir."
        )
    return m


def write(df: pd.DataFrame, path: Path = SYNTHETIC_FILE) -> Path:
    """Write in the RAW dialect, so the pipeline reads it with the same code."""
    inverse = {v: k for k, v in RAW_COLUMNS.items()}
    out = df.rename(columns=inverse)[list(RAW_COLUMNS)]
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False, sep=RAW_SEP, encoding=RAW_ENCODING, lineterminator="\n")
    return path


def describe(df: pd.DataFrame, *, m: dict | None = None) -> str:
    """Report the structural properties, so 'same structure' is checkable.

    Everything printed here is also asserted by `check_structure`. The report is
    for a human deciding whether the stand-in is fit to publish; the assertions
    are for the case where nobody is reading.
    """
    m = m or _measure(df)
    ranking = m["ranking"]
    ticket = m["ticket"]

    lines = [
        "Propriedades estruturais do dado sintetico",
        "(devem ficar PROXIMAS das do dado real, nunca iguais)",
        "",
        f"  linhas                              {len(df)}",
        f"  lojas x meses                       {df.loja.nunique()} x {df.mes_nome.nunique()}",
        f"  nulos                               {int(df.isna().sum().sum())}",
        f"  pares (mes, evento) distintos       {m['n_event_pairs']}  (12 = confundimento preservado)",
        "",
        f"  aluguel: desvio entre lojas         {m['rent_between']:6.2f}",
        f"  aluguel: desvio dentro da loja      {m['rent_within']:6.2f}   "
        f"(razao {m['rent_between'] / m['rent_within']:.1f}x -> atributo de loja)",
        f"  degrau de julho                     {m['july_step']:+.2f}%",
        f"  aluguel % das vendas                {m['rent_share'].min():.2f}% a {m['rent_share'].max():.2f}%",
        "",
        f"  fluxo: corr minima entre lojas      {m['flow_cross_corr'].min():.3f}",
        f"  fluxo: corr mediana entre lojas     {np.median(m['flow_cross_corr']):.3f}   (sinal do shopping)",
        "",
        f"  corr vendas~fluxo AGRUPADA          {m['pooled']:.3f}   <- tem de ser FRACA",
        f"  corr vendas~fluxo within            {m['within']:.3f}   <- tem de ser FORTE",
        f"  corr entre lojas (vendas, fluxo)    {m['between_stores']:+.3f}",
        f"  elasticidade within                 {m['elasticity']:.3f}",
        "     as tres primeiras linhas acima sao o paradoxo de Simpson do dataset.",
        "     Se a agrupada subir para perto da within, o gerador perdeu",
        "     a propriedade central e a EDA deixa de fazer sentido nele.",
        "",
        "  alto ticket, baixo trafego:",
        f"    maior vendas/m2                   {ranking.index[0]} ({ranking.iloc[0]:.1f})",
        f"    menor fluxo do shopping           {m['min_flow_store']} "
        f"({m['means']['fluxo_mil'].min():.2f} mil)",
        f"    vendas por mil visitantes         {ticket.iloc[0]:.1f} na lider contra "
        f"{ticket.iloc[1]:.1f} na segunda ({m['ticket_lead']:.2f}x)",
        "     e este caso que torna a dispersao agrupada enganosa.",
        "",
        f"  ranking x ordem alfabetica          rho = {m['alpha_rho']:+.3f}   "
        "<- perto de +1 seria o defeito",
        "  ranking de vendas/m2 (maior -> menor):",
        *[
            f"    {i:>2}. {loja:<20} {valor:>8.1f}   fluxo {m['means']['fluxo_mil'][loja]:>5.2f}"
            for i, (loja, valor) in enumerate(ranking.items(), start=1)
        ],
        "",
        f"  pico de vendas                      mes {m['sales_index'].idxmax()} ({m['sales_index'].max():.3f})",
        f"  vale de vendas                      mes {m['sales_index'].idxmin()} ({m['sales_index'].min():.3f})",
        f"  vendas/visitante indexada nov/dez   {m['vpv_index'].loc[11]:.3f} / "
        f"{m['vpv_index'].loc[12]:.3f}   (<1 = evento traz gente, nao ticket)",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="src.pipeline.generate_synthetic", description=__doc__)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--out", type=Path, default=SYNTHETIC_FILE)
    args = parser.parse_args(argv)

    # `generate` already ran `check_structure` and raised if anything slipped;
    # measuring once more here only to hand the same numbers to `describe`.
    df = generate(args.seed)
    m = check_structure(df)
    path = write(df, args.out)
    print(describe(df, m=m))
    print("\n  todas as propriedades acima passaram em check_structure()")
    print(f"\nescrito: {path}")
    print("\nPara rodar o pipeline em cima dele:")
    print("  uv run --no-sync python -m src.pipeline --source synthetic")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
