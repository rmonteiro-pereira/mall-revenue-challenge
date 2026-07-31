"""One command runs everything: ingest -> validate -> clean -> features -> write.

    uv run python -m src.pipeline                    # over data/raw/base_shopping.csv
    uv run python -m src.pipeline --source synthetic # over the generated file
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from src.pipeline.clean import clean
from src.pipeline.config import (
    PROCESSED_DIR,
    RAW_FILE,
    SCHEMA_DIM_LOJA,
    SCHEMA_FATO,
    SCHEMA_SERIE_MENSAL,
    SYNTHETIC_FILE,
)
from src.pipeline.features import build_dim_loja, build_serie_mensal
from src.pipeline.ingest import IngestError, read_raw
from src.pipeline.io import assert_no_field_separator_in_text, write_table
from src.pipeline.validate import SchemaError, validate_fato


def run(source: Path, out_dir: Path = PROCESSED_DIR) -> dict[str, pd.DataFrame]:
    print(f"[1/5] ingest      {source}")
    raw = read_raw(source)
    print(f"      {len(raw)} rows, {len(raw.columns)} columns")

    print("[2/5] clean")
    fato = clean(raw)

    print("[3/5] validate")
    report = validate_fato(fato, strict=True)
    print(report.render())

    print("[4/5] features")
    dim_loja = build_dim_loja(fato)
    serie_mensal = build_serie_mensal(fato)

    print(f"[5/5] write       {out_dir}")
    tables = {
        "fato_loja_mes.csv": (fato, SCHEMA_FATO),
        "dim_loja.csv": (dim_loja, SCHEMA_DIM_LOJA),
        "serie_mensal.csv": (serie_mensal, SCHEMA_SERIE_MENSAL),
    }
    for name, (df, schema) in tables.items():
        assert_no_field_separator_in_text(df)
        path = write_table(df, out_dir / name, schema)
        print(f"      {path.name:22s} {len(df):>4d} rows x {len(df.columns)} cols")

    return {
        "fato_loja_mes": fato,
        "dim_loja": dim_loja,
        "serie_mensal": serie_mensal,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="src.pipeline", description=__doc__)
    parser.add_argument(
        "--source",
        choices=("raw", "synthetic"),
        default="raw",
        help="raw = employer data (gitignored); synthetic = generated stand-in",
    )
    parser.add_argument(
        "--out-dir", type=Path, default=PROCESSED_DIR, help="output directory"
    )
    args = parser.parse_args(argv)

    source = RAW_FILE if args.source == "raw" else SYNTHETIC_FILE
    try:
        run(source, args.out_dir)
    except (IngestError, SchemaError, ValueError) as exc:
        print(f"\nPIPELINE FAILED\n{exc}", file=sys.stderr)
        return 1

    print("\nOK - data/processed/ is up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
