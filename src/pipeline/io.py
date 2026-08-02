"""Step 5 - write the tidy CSVs in the one dialect the contract allows.

','  field separator, '.' decimal, UTF-8 without BOM, LF line endings, header
always present. Writing goes through `write_table` only, so the dialect cannot
drift between files.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.pipeline.config import OUT_ENCODING, OUT_LINE_TERMINATOR, OUT_SEP


def write_table(df: pd.DataFrame, path: Path, schema: tuple[str, ...]) -> Path:
    if list(df.columns) != list(schema):
        raise ValueError(
            f"refusing to write {path.name}: column mismatch.\n"
            f"  expected: {list(schema)}\n"
            f"  got:      {list(df.columns)}"
        )

    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(
        path,
        index=False,
        sep=OUT_SEP,
        encoding=OUT_ENCODING,
        lineterminator=OUT_LINE_TERMINATOR,
        decimal=".",
    )
    return path


def assert_no_field_separator_in_text(df: pd.DataFrame) -> None:
    """A store or event name containing ',' would shift every column right.

    pandas would quote it correctly, but Power BI's generated M code splits on
    ',' with quote handling that people disable while debugging. Cheaper to know
    now than to find it in a dashboard.
    """
    offenders: dict[str, list[str]] = {}
    for col in df.select_dtypes(include=["object", "string"]).columns:
        bad = df[col].dropna().astype(str)
        bad = bad[bad.str.contains(OUT_SEP, regex=False)]
        if not bad.empty:
            offenders[col] = sorted(bad.unique().tolist())
    if offenders:
        raise ValueError(
            f"text values contain the field separator {OUT_SEP!r}: {offenders}. "
            "Rename them upstream or change OUT_SEP for every layer at once."
        )
