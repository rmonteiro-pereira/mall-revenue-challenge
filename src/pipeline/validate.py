"""Step 3 - explicit schema validation. Fails loud, never warns and continues.

Every check here is a claim other lanes are already relying on: 120 rows,
10 stores x 12 months, zero nulls, zero duplicates, and evento being a function
of the month. If one breaks, the tidy files must not be written - a silently
wrong fato_loja_mes.csv propagates into three other deliverables.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from src.pipeline.config import (
    MEASURES,
    MONTHS,
    N_MONTHS,
    N_ROWS,
    N_STORES,
    SCHEMA_FATO,
)


class SchemaError(AssertionError):
    """Raised when the cleaned frame violates the contract."""


@dataclass
class ValidationReport:
    checks: list[tuple[str, bool, str]] = field(default_factory=list)

    def add(self, name: str, ok: bool, detail: str = "") -> None:
        self.checks.append((name, ok, detail))

    @property
    def failures(self) -> list[tuple[str, bool, str]]:
        return [c for c in self.checks if not c[1]]

    def render(self) -> str:
        lines = []
        for name, ok, detail in self.checks:
            mark = "OK  " if ok else "FAIL"
            lines.append(f"  [{mark}] {name}" + (f" - {detail}" if detail else ""))
        return "\n".join(lines)


def validate_fato(df: pd.DataFrame, *, strict: bool = True) -> ValidationReport:
    """Validate the cleaned fact table against docs/CONTRATO.md.

    `strict=False` reports without raising - used by the notebook to show the
    checks rather than to gate the write.
    """
    r = ValidationReport()

    r.add(
        "column schema and order",
        list(df.columns) == list(SCHEMA_FATO),
        f"got {list(df.columns)}",
    )
    r.add("row count == 120", len(df) == N_ROWS, f"got {len(df)}")

    n_lojas = df["loja"].nunique()
    n_meses = df["mes_num"].nunique()
    r.add("10 distinct stores", n_lojas == N_STORES, f"got {n_lojas}")
    r.add("12 distinct months", n_meses == N_MONTHS, f"got {n_meses}")

    nulls = int(df.isna().sum().sum())
    r.add("zero nulls", nulls == 0, f"got {nulls}")

    dupes = int(df.duplicated().sum())
    r.add("zero duplicate rows", dupes == 0, f"got {dupes}")

    key_dupes = int(df.duplicated(subset=["loja", "mes_num"]).sum())
    r.add("(loja, mes_num) is unique", key_dupes == 0, f"got {key_dupes}")

    counts = df.groupby("loja", observed=True).size()
    r.add(
        "every store has exactly 12 months",
        bool((counts == N_MONTHS).all()),
        f"offenders: {counts[counts != N_MONTHS].to_dict()}",
    )

    r.add(
        "mes_num in 1..12",
        bool(df["mes_num"].between(1, 12).all()),
        f"range {df['mes_num'].min()}..{df['mes_num'].max()}",
    )
    mapping_ok = bool(
        (df["mes_nome"].map({m: i for i, m in enumerate(MONTHS, 1)}) == df["mes_num"]).all()
    )
    r.add("mes_num matches mes_nome", mapping_ok)

    for col in MEASURES:
        r.add(
            f"{col} is finite and > 0",
            bool(df[col].gt(0).all() and df[col].notna().all()),
            f"min={df[col].min()}",
        )

    # evento is a deterministic function of the month: 12 events for 12 months.
    # This is not a data defect - it is the confounding the model card must name.
    pairs = df[["mes_num", "evento"]].drop_duplicates()
    r.add(
        "evento is a function of mes_num (perfect confounding, expected)",
        len(pairs) == N_MONTHS,
        f"{len(pairs)} distinct (mes_num, evento) pairs",
    )

    if strict and r.failures:
        raise SchemaError(
            "schema validation failed - refusing to write data/processed/:\n"
            + r.render()
        )
    return r
