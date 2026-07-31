"""Record WHICH dataset a build of data/processed/ came from.

The problem this closes: every downstream artefact used to cite
`data/processed/fato_loja_mes.csv` as its source. That path is identical whether
the numbers came from the employer's file or from the synthetic stand-in, so a
reader could not tell the two runs apart. The evaluator reads 0.9297 in the
delivered report, runs the public repo, gets 0.9092, and finds nothing anywhere
explaining that those are two different sources.

`data/processed/_fonte.json` is written on every pipeline run and answers
"where did these numbers come from", not "which file was opened".

Contract for the other lanes - these three fields are the stable interface:

    rotulo   "empregador" | "sintetico"   <- the discriminator; propagate THIS
    nota     a ready-to-print sentence     <- CH-4 prints it verbatim
    sha256   hash of the source file       <- distinguishes two synthetic builds

`gerado_em` is informational. Do NOT propagate it into reports/*.json: it would
make every rendered artefact differ on each run for no reason.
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


def build_record(source: Path, n_rows: int) -> dict:
    label = label_for(source)
    return {
        "rotulo": label,
        "nota": NOTA_EMPLOYER if label == LABEL_EMPLOYER else NOTA_SYNTHETIC,
        "arquivo_origem": _relative(source),
        "sha256": sha256_of(source),
        "linhas": n_rows,
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "aviso": (
            "Nao propague 'gerado_em' para reports/*.json - mudaria a cada execucao. "
            "Propague 'rotulo' e imprima 'nota'."
        ),
    }


def write_provenance(source: Path, n_rows: int, out_dir: Path = PROCESSED_DIR) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / FONTE_FILE_NAME
    path.write_text(
        json.dumps(build_record(source, n_rows), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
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
    return json.loads(path.read_text(encoding="utf-8"))
