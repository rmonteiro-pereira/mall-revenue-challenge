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
from src.pipeline.provenance import ProvenanceError, read_provenance, write_provenance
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

    # Written last, and only if every CSV above landed: a _fonte.json sitting
    # next to a half-written build would vouch for numbers that do not exist.
    fonte = write_provenance(source, len(fato), fato["loja"].nunique(), out_dir)
    record = read_provenance(out_dir)
    print(f"      {fonte.name:22s} rotulo={record['rotulo']}  sha256={record['sha256'][:12]}...")

    return {
        "fato_loja_mes": fato,
        "dim_loja": dim_loja,
        "serie_mensal": serie_mensal,
    }


def resolve_source(choice: str) -> Path:
    """Pick the input file, and always say out loud which one was chosen.

    'auto' is the default because data/raw/ is gitignored: on a fresh clone it
    does not exist, and a pipeline whose headline command only works on the
    machine that wrote it is not reproducible. Falling back is fine; falling
    back *quietly* is not - reading synthetic numbers as if they were the
    employer's would be a silent, expensive mistake.
    """
    if choice == "raw":
        return RAW_FILE
    if choice == "synthetic":
        return SYNTHETIC_FILE

    if RAW_FILE.exists():
        print(f"[fonte] dado do empregador: {RAW_FILE}")
        return RAW_FILE
    print(
        "[fonte] data/raw/ nao encontrado -> usando o SUBSTITUTO SINTETICO\n"
        f"        {SYNTHETIC_FILE}\n"
        "        Os numeros abaixo NAO sao do empregador. Reproduzem a estrutura\n"
        "        do problema, nunca os valores. Para rodar sobre o dado real,\n"
        "        coloque base_shopping.csv em data/raw/ e rode de novo."
    )
    return SYNTHETIC_FILE


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="src.pipeline", description=__doc__)
    parser.add_argument(
        "--source",
        choices=("auto", "raw", "synthetic"),
        default="auto",
        help=(
            "auto (padrao) = raw se existir, senao synthetic; "
            "raw = dado do empregador (gitignored); synthetic = substituto gerado"
        ),
    )
    parser.add_argument(
        "--out-dir", type=Path, default=PROCESSED_DIR, help="output directory"
    )
    args = parser.parse_args(argv)

    source = resolve_source(args.source)
    if source == SYNTHETIC_FILE and not source.exists():
        print(
            "\nPIPELINE FAILED\n"
            f"substituto sintetico nao encontrado: {source}\n"
            "gere com: uv run --no-sync python -m src.pipeline.generate_synthetic",
            file=sys.stderr,
        )
        return 1
    try:
        run(source, args.out_dir)
    except (IngestError, SchemaError, ProvenanceError, ValueError) as exc:
        print(f"\nPIPELINE FAILED\n{exc}", file=sys.stderr)
        return 1

    print("\nOK - data/processed/ is up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
