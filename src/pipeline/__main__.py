"""One command runs the whole chain: ingest -> clean -> validate -> features -> write.

    mall pipeline                    # raw se existir, senão o sintético
    mall pipeline --source synthetic

As etapas moram AQUI, na ordem em que rodam (ex ingest.py, clean.py,
validate.py, features.py, io.py — módulos de 50-115 linhas para uma cadeia
linear que ninguém procura separada do pipeline). `validate_fato` continua a
regra do mandato — validação que FALHA ALTO — agora como seção nomeada da
cadeia, com o mesmo comportamento e os mesmos testes.
"""

from __future__ import annotations

from pathlib import Path
import pandas as pd
from dataclasses import dataclass, field
import sys

from src.pipeline import (
    MEASURES,
    MONTHS,
    MONTH_TO_EVENT,
    MONTH_TO_NUM,
    N_MONTHS,
    N_ROWS,
    N_STORES,
    OUT_ENCODING,
    OUT_LINE_TERMINATOR,
    OUT_SEP,
    PROCESSED_DIR,
    RAW_COLUMNS,
    RAW_ENCODING,
    RAW_FILE,
    RAW_SEP,
    ROUND_DERIVED,
    SCHEMA_DIM_LOJA,
    SCHEMA_FATO,
    SCHEMA_SERIE_MENSAL,
    SYNTHETIC_FILE,
)
from src.pipeline.provenance import ProvenanceError, read_provenance, write_provenance


# --------------------------------------------------------------------------- #
# ingest (ex-ingest.py) — Step 1 - read the raw employer file exactly as it is on disk.
# --------------------------------------------------------------------------- #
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


# --------------------------------------------------------------------------- #
# clean (ex-clean.py) — Step 2 - normalise types and add the sort key.
# --------------------------------------------------------------------------- #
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
            "names in src.pipeline MONTHS."
        )
    out["mes_num"] = out["mes_nome"].map(MONTH_TO_NUM).astype("int64")

    # mes_num, never mes_nome: sorting month names alphabetically puts Abril
    # before Janeiro and destroys every seasonal read.
    out = out.sort_values(["loja", "mes_num"], kind="stable").reset_index(drop=True)
    return out[list(SCHEMA_FATO)]


# --------------------------------------------------------------------------- #
# validate (ex-validate.py) — Step 3 - explicit schema validation. Fails loud, never warns and continues.
# --------------------------------------------------------------------------- #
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


# --------------------------------------------------------------------------- #
# features (ex-features.py) — Step 4 - build the two derived tables from the fact table.
# --------------------------------------------------------------------------- #
def build_dim_loja(fato: pd.DataFrame) -> pd.DataFrame:
    """Store-level attributes: the 12-month mean of each measure.

    `aluguel_pct_vendas` is in PERCENT units (7.25 means 7.25% of sales), and is
    a ratio of means over the year - not the mean of monthly ratios. The two
    differ by less than 0.01 p.p. here, but the definition is pinned so nobody
    reproduces a slightly different number.
    """
    g = fato.groupby("loja", observed=True)
    dim = g.agg(
        aluguel_m2_medio=("aluguel_m2", "mean"),
        vendas_m2_media=("vendas_m2", "mean"),
        fluxo_mil_medio=("fluxo_mil", "mean"),
    ).reset_index()

    dim["aluguel_pct_vendas"] = 100.0 * dim["aluguel_m2_medio"] / dim["vendas_m2_media"]

    for col in SCHEMA_DIM_LOJA[1:]:
        dim[col] = dim[col].round(ROUND_DERIVED)

    dim = dim.sort_values("loja", kind="stable").reset_index(drop=True)
    return dim[list(SCHEMA_DIM_LOJA)]


def build_serie_mensal(fato: pd.DataFrame) -> pd.DataFrame:
    """Mall-level monthly series, ordered by mes_num.

    - `vendas_por_visitante` is the MEAN OF PER-STORE RATIOS, not the ratio of
      the two columns next to it. Each store's sales/footfall is computed first,
      then averaged with equal weight per store. Ratio-of-means would weight the
      big stores more and shifts the seasonal read by up to 0.4 p.p. - enough to
      change which month looks like the best ticket month. See
      docs/_processo/CONTRATO-ISSUES.md issue #2.
      It is a unit-free proxy for ticket size, NOT revenue per visitor in R$:
      the numerator is per square metre and the denominator is in thousands.
    - `indice_vendas` / `indice_fluxo` are normalised by the annual mean of the
      monthly means, so 1.0 = the year's average month.
    """
    g = fato.groupby(["mes_num", "mes_nome"], observed=True)
    serie = g.agg(
        vendas_m2_media=("vendas_m2", "mean"),
        fluxo_mil_medio=("fluxo_mil", "mean"),
    ).reset_index()

    serie["evento"] = serie["mes_nome"].map(MONTH_TO_EVENT)
    if serie["evento"].isna().any():
        # Fall back to the label carried in the data rather than the config map.
        observed = (
            fato[["mes_num", "evento"]].drop_duplicates().set_index("mes_num")["evento"]
        )
        serie["evento"] = serie["evento"].fillna(serie["mes_num"].map(observed))

    per_store_ratio = fato["vendas_m2"] / fato["fluxo_mil"]
    serie["vendas_por_visitante"] = serie["mes_num"].map(
        per_store_ratio.groupby(fato["mes_num"]).mean()
    )
    serie["indice_vendas"] = serie["vendas_m2_media"] / serie["vendas_m2_media"].mean()
    serie["indice_fluxo"] = serie["fluxo_mil_medio"] / serie["fluxo_mil_medio"].mean()

    for col in (
        "vendas_m2_media",
        "fluxo_mil_medio",
        "vendas_por_visitante",
        "indice_vendas",
        "indice_fluxo",
    ):
        serie[col] = serie[col].round(ROUND_DERIVED)

    serie = serie.sort_values("mes_num", kind="stable").reset_index(drop=True)
    return serie[list(SCHEMA_SERIE_MENSAL)]


# --------------------------------------------------------------------------- #
# io (ex-io.py) — Step 5 - write the tidy CSVs in the one dialect the contract allows.
# --------------------------------------------------------------------------- #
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


def executar(source: str = "auto", out_dir: Path = PROCESSED_DIR) -> int:
    """Resolve a fonte (auto/raw/synthetic) e roda o pipeline inteiro.

    Argumentos de linha de comando moram em `src/cli.py`.
    """
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    origem = resolve_source(source)
    if origem == SYNTHETIC_FILE and not origem.exists():
        print(
            "\nPIPELINE FAILED\n"
            f"substituto sintetico nao encontrado: {origem}\n"
            "gere com: uv run --no-sync mall synthetic --so-gerar",
            file=sys.stderr,
        )
        return 1
    try:
        run(origem, out_dir)
    except (IngestError, SchemaError, ProvenanceError, ValueError) as exc:
        print(f"\nPIPELINE FAILED\n{exc}", file=sys.stderr)
        return 1

    print("\nOK - data/processed/ is up to date.")
    return 0


if __name__ == "__main__":
    # Os argumentos moram em `src/cli.py`; aqui só se delega.
    from src.cli import main as _mall

    raise SystemExit(_mall(["pipeline", *sys.argv[1:]]))
