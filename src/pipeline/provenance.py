"""Record WHICH dataset a build of data/processed/ came from.

The problem this closes: every downstream artefact used to cite
`data/processed/fato_loja_mes.csv` as its source. That path is identical whether
the numbers came from the employer's file or from the synthetic stand-in, so a
reader could not tell the two runs apart. The evaluator reads 0.9297 in the
delivered report, runs the public repo, gets 0.9092, and finds nothing anywhere
explaining that those are two different sources.

`data/processed/_fonte.json` is written on every pipeline run and answers
"where did these numbers come from", not "which file was opened".

Contract for the other lanes - these fields are the stable interface:

    rotulo    "empregador" | "sintetico"  <- the discriminator; propagate THIS
    caminho   repo-relative source path
    sha256    hash of the source file     <- separates two synthetic builds
    linhas    rows read from the source
    lojas     distinct stores in the source
    nota      a ready-to-print sentence

`gerado_em` is informational. Do NOT propagate it into reports/*.json: it would
make every rendered artefact differ on each run for no reason.

KEY NAMES ARE LOAD-BEARING
--------------------------
`src/analysis/proveniencia.py` reads this file and accepts a fixed set of spellings
per field, falling through silently when none match. The path field is read from
("caminho", "caminho_origem", "origem", "arquivo", "path", "source") - and the
name this module used first, `arquivo_origem`, was on none of them. Nothing
crashed: the label and hash resolved and the origin path just vanished from every
reports/*.json. `tests/test_provenance_interop.py` now fails on that instead.

`caminho` is the spelling docs/MANDATE-CH1-FONTE.md specifies and the one CH-2's
own tests use, so it is the one emitted here.

ONE SENTENCE, NOT TWO
---------------------
CH-2 exposes `uma_linha()`, which composes the printable sentence from its own
label descriptions. `nota` here is the same sentence written independently. For
anything rendered - report header, slide footer, dashboard - prefer CH-2's
`uma_linha()`, so there is a single source and the two cannot drift apart. `nota`
is for a reader opening _fonte.json directly.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from src.pipeline.config import PROCESSED_DIR, RAW_FILE, ROOT

FONTE_FILE_NAME = "_fonte.json"

LABEL_EMPLOYER = "empregador"
LABEL_SYNTHETIC = "sintetico"

# The fields a consumer may index without checking. Adding one here is a
# contract change; removing one breaks CH-2 and CH-4.
REQUIRED_KEYS = ("rotulo", "caminho", "sha256", "linhas", "lojas", "nota", "gerado_em")

NOTA_EMPLOYER = (
    "Apurado sobre a base fornecida pelo empregador. Uma reprodução pública roda "
    "sobre o substituto sintético e produz valores próximos, não idênticos."
)
NOTA_SYNTHETIC = (
    "Apurado sobre o SUBSTITUTO SINTÉTICO, não sobre a base do empregador. O "
    "gerador reproduz a estrutura do problema, nunca os valores: os números aqui "
    "ficam próximos dos da base real, não idênticos."
)


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def label_for(source: Path) -> str:
    """Employer data is exactly the one file the pipeline treats as confidential."""
    return LABEL_EMPLOYER if source.resolve() == RAW_FILE.resolve() else LABEL_SYNTHETIC


def _relative(path: Path) -> str:
    """Repo-relative, forward slashes - the JSON must not leak a local absolute path."""
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.name


def build_record(source: Path, n_rows: int, n_stores: int) -> dict:
    label = label_for(source)
    return {
        "rotulo": label,
        "nota": NOTA_EMPLOYER if label == LABEL_EMPLOYER else NOTA_SYNTHETIC,
        # 'caminho' - not 'caminho_origem', not 'arquivo_origem'. See the module
        # docstring: the wrong spelling drops this field from reports/*.json
        # without raising anything anywhere.
        "caminho": _relative(source),
        "sha256": sha256_of(source),
        "linhas": n_rows,
        "lojas": n_stores,
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "aviso": (
            "Nao propague 'gerado_em' para reports/*.json - mudaria a cada execucao. "
            "Propague 'rotulo' e imprima 'nota'."
        ),
    }


class ProvenanceError(RuntimeError):
    """Raised when the provenance record cannot be written."""


def write_provenance(
    source: Path, n_rows: int, n_stores: int, out_dir: Path = PROCESSED_DIR
) -> Path:
    """Write the record, or fail loudly.

    Never swallow a write error here. A build that produced three CSVs but no
    _fonte.json looks exactly like a build from before this file existed, and the
    absence would be read as "old run" instead of "the label is missing" - which
    is the ambiguity this module was added to remove.
    """
    path = out_dir / FONTE_FILE_NAME
    if not source.exists():
        # Separated from the write failure below so the message names the real
        # cause instead of blaming the output directory.
        raise ProvenanceError(
            f"nao da para registrar a procedencia: a origem {source} nao existe."
        )
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(build_record(source, n_rows, n_stores), ensure_ascii=False, indent=2)
            + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        raise ProvenanceError(
            f"nao foi possivel escrever {path}: {exc}\n"
            "Os CSVs foram escritos mas a procedencia nao, entao nao da para dizer "
            "se estes numeros vieram da base do empregador ou do sintetico. "
            "Corrija a escrita e rode o pipeline de novo."
        ) from exc
    return path


def read_provenance(out_dir: Path = PROCESSED_DIR) -> dict:
    """For CH-2 / CH-3 / CH-4. Fails loudly rather than defaulting to a label.

    Guessing 'empregador' when the file is missing would put an unearned claim of
    provenance on a rendered deliverable, which is the exact failure this module
    exists to prevent.
    """
    path = out_dir / FONTE_FILE_NAME
    if not path.exists():
        raise FileNotFoundError(
            f"{path} nao existe - nao da para afirmar a origem dos numeros.\n"
            "Rode o pipeline primeiro: uv run --no-sync python -m src.pipeline"
        )
    record = json.loads(path.read_text(encoding="utf-8"))

    # A _fonte.json written by an older version of this module is worse than
    # none: callers index it directly and get a bare KeyError pointing at the
    # reader instead of at the stale build.
    faltando = [k for k in REQUIRED_KEYS if k not in record]
    if faltando:
        raise ProvenanceError(
            f"{path} nao tem {faltando} - foi escrito por uma versao anterior "
            "deste modulo.\nRode o pipeline de novo para regravar: "
            "uv run --no-sync python -m src.pipeline"
        )
    return record
