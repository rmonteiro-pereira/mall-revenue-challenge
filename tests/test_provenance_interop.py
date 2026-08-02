"""The key names in _fonte.json are a contract with CH-2. Hold them.

This exists because the mismatch it guards against is SILENT. CH-2's reader
accepts a fixed set of spellings per field and falls through when none match -
no exception, no warning. The first version of provenance.py named the path
field `arquivo_origem`, which is on none of CH-2's lists: the label and hash
resolved fine and the origin path just vanished from every reports/*.json.

Nothing failed. That is exactly why it needs a test.

Reads the accepted spellings out of CH-2's module rather than restating them,
so if that lane narrows its tuples this test starts failing instead of the
deliverable quietly losing a field.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from src.pipeline.config import ROOT
from src.pipeline.provenance import (
    LABEL_EMPLOYER,
    LABEL_SYNTHETIC,
    ProvenanceError,
    build_record,
    write_provenance,
)

CH2_MODULE = ROOT / "src" / "analysis" / "proveniencia.py"


def _ch2_key_tuples() -> dict[str, tuple[str, ...]]:
    """Pull the _CHAVES_* tuples out of CH-2's source without importing it.

    Parsing beats importing here: the module pulls in ch2.paths and would drag
    that lane's whole path setup into this test for three literals.
    """
    tree = ast.parse(CH2_MODULE.read_text(encoding="utf-8"))
    return {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and getattr(node.targets[0], "id", "").startswith("_CHAVES")
    }


requires_ch2 = pytest.mark.skipif(
    not CH2_MODULE.exists(),
    reason="src/analysis/proveniencia.py not merged yet",
)


@pytest.fixture
def record() -> dict:
    return build_record(ROOT / "data" / "synthetic" / "base_shopping_synthetic.csv", 120, 10)


@requires_ch2
@pytest.mark.parametrize("campo", ["_CHAVES_ROTULO", "_CHAVES_CAMINHO", "_CHAVES_HASH"])
def test_every_field_ch2_reads_resolves(record: dict, campo: str) -> None:
    aceitas = _ch2_key_tuples()[campo]
    casadas = [k for k in aceitas if k in record and record[k] not in (None, "")]
    assert casadas, (
        f"nenhuma chave de _fonte.json casa com {campo} = {aceitas}.\n"
        f"chaves emitidas: {sorted(record)}\n"
        "A CH-2 nao levanta erro nesse caso - o campo apenas some do "
        "reports/*.json. Ver o docstring de src/pipeline/provenance.py."
    )


@requires_ch2
def test_label_is_one_ch2_recognises(record: dict) -> None:
    descricoes = next(
        ast.literal_eval(n.value)
        for n in ast.parse(CH2_MODULE.read_text(encoding="utf-8")).body
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "DESCRICOES"
    )
    assert record["rotulo"] in descricoes
    # 'desconhecido' is CH-2's "I refuse to guess" state. If CH-1 ever emits it
    # as a label, the pipeline is asserting ignorance it does not have.
    assert record["rotulo"] != "desconhecido"


def test_the_two_labels_are_the_agreed_spellings() -> None:
    assert (LABEL_EMPLOYER, LABEL_SYNTHETIC) == ("empregador", "sintetico")


def test_source_path_is_repo_relative(record: dict) -> None:
    caminho = record["caminho"]
    assert not Path(caminho).is_absolute(), f"caminho absoluto vazaria a maquina local: {caminho}"
    assert "\\" not in caminho, "use barras normais, nao separador do Windows"


def test_record_carries_the_cheap_sanity_counts(record: dict) -> None:
    assert record["linhas"] == 120
    assert record["lojas"] == 10


def test_label_actually_changes_when_the_source_changes(tmp_path, monkeypatch) -> None:
    """The requirement this whole file exists for.

    Without it the label rots exactly like the old `fonte_dos_dados`: present in
    every artefact, identical in every run, distinguishing nothing.

    Uses stand-in files rather than the real data/raw/, so this passes on a clean
    clone too - where the employer file is precisely what does not exist.
    """
    import src.pipeline.provenance as prov

    falso_raw = tmp_path / "base_shopping.csv"
    falso_raw.write_text("origem;fingindo;ser;o;do;empregador\n", encoding="utf-8")
    falso_sint = tmp_path / "base_shopping_synthetic.csv"
    falso_sint.write_text("origem;fingindo;ser;o;sintetico\n", encoding="utf-8")

    monkeypatch.setattr(prov, "RAW_FILE", falso_raw)

    empregador = prov.write_provenance(falso_raw, 120, 10, tmp_path / "emp")
    sintetico = prov.write_provenance(falso_sint, 120, 10, tmp_path / "sin")

    a = json.loads(empregador.read_text(encoding="utf-8"))
    b = json.loads(sintetico.read_text(encoding="utf-8"))

    assert a["rotulo"] == LABEL_EMPLOYER
    assert b["rotulo"] == LABEL_SYNTHETIC
    assert a["rotulo"] != b["rotulo"], "o rotulo nao distingue as duas execucoes"
    assert a["caminho"] != b["caminho"]
    # Two runs over different bytes must be tellable apart even if a future
    # refactor breaks the label.
    assert a["sha256"] != b["sha256"]


def test_write_failure_is_loud(tmp_path: Path) -> None:
    """Requirement 3: silence here reintroduces the exact problem."""
    from src.pipeline.config import SYNTHETIC_FILE

    bloqueado = tmp_path / "bloqueado"
    bloqueado.write_text("sou um arquivo, nao um diretorio", encoding="utf-8")

    with pytest.raises(ProvenanceError):
        write_provenance(SYNTHETIC_FILE, 120, 10, bloqueado)
