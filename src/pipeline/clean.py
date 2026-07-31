"""Step 2 - normalise types and add the sort key.

The employer file is already tidy, so this step is mostly defensive: it strips
whitespace, coerces measures to float and derives `mes_num`. Every transform is
idempotent and loud on failure - a silent coercion to NaN here would surface as
a wrong number in someone else's slide.
"""

from __future__ import annotations

import pandas as pd

from src.pipeline.config import MEASURES, MONTH_TO_NUM, SCHEMA_FATO


class CleanError(RuntimeError):
    """Raised when a value cannot be normalised without guessing."""


def clean(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()

    for col in ("loja", "mes_nome", "evento"):
        out[col] = out[col].astype("string").str.strip()

    for col in MEASURES:
        numeric = pd.to_numeric(out[col], errors="coerce")
        bad = numeric.isna() & out[col].notna()
        if bad.any():
            raise CleanError(
                f"column '{col}' has {int(bad.sum())} value(s) that are not numeric: "
                f"{out.loc[bad, col].unique().tolist()[:5]}"
            )
        out[col] = numeric.astype("float64")

    unknown = sorted(set(out["mes_nome"].dropna()) - set(MONTH_TO_NUM))
    if unknown:
        raise CleanError(
            f"unknown month name(s): {unknown}. Expected the 12 Portuguese month "
            "names in src/pipeline/config.MONTHS."
        )
    out["mes_num"] = out["mes_nome"].map(MONTH_TO_NUM).astype("int64")

    # mes_num, never mes_nome: sorting month names alphabetically puts Abril
    # before Janeiro and destroys every seasonal read.
    out = out.sort_values(["loja", "mes_num"], kind="stable").reset_index(drop=True)
    return out[list(SCHEMA_FATO)]
