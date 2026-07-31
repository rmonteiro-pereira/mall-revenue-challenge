"""Step 1 - read the raw employer file exactly as it is on disk.

No cleaning happens here beyond decoding and renaming. Anything that changes a
value belongs in clean.py, so the diff between raw and clean stays auditable.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.pipeline.config import RAW_COLUMNS, RAW_ENCODING, RAW_SEP


class IngestError(RuntimeError):
    """Raised when the source file is missing or does not have the expected columns."""


def read_raw(path: Path) -> pd.DataFrame:
    """Read the source CSV and rename columns to internal snake_case names.

    The employer file is ';' separated, UTF-8 *with BOM*, decimal '.'. Reading it
    with pandas defaults silently produces a single-column frame, so the dialect
    is pinned rather than sniffed.
    """
    if not path.exists():
        raise IngestError(
            f"source file not found: {path}\n"
            "data/raw/ is employer data and is gitignored on purpose - it is not "
            "in the repo. Either place base_shopping.csv there, or run over the "
            "synthetic stand-in:\n"
            "    uv run --no-sync python -m src.pipeline --source synthetic\n"
            "(--source auto, the default, already falls back to synthetic by itself)"
        )

    df = pd.read_csv(
        path,
        sep=RAW_SEP,
        encoding=RAW_ENCODING,
        decimal=".",
        dtype={"Mês": "string", "Nome da Loja": "string", "Evento/Feriado": "string"},
    )

    missing = [c for c in RAW_COLUMNS if c not in df.columns]
    if missing:
        raise IngestError(
            f"raw file is missing expected columns: {missing}\n"
            f"columns found: {list(df.columns)}"
        )

    df = df.rename(columns=RAW_COLUMNS)
    return df[list(RAW_COLUMNS.values())]
