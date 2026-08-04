"""Writes the PBIP project to ``powerbi/`` from the emitters in ``model.py`` and ``report.py``.

The build is deterministic: same code, same bytes. ``tests/test_powerbi_v2.py`` re-runs it against
what is committed, so a hand edit to ``powerbi/**`` survives at most one commit — the fix belongs
in the emitter, never in the output.

Line endings are deliberate: ``.tmdl`` is CRLF (Power BI Desktop rejects LF-only TMDL and the
``.gitattributes`` marks it ``-text``), everything JSON is LF (normalized by git anyway).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from shopping_ai.powerbi import model, report
from shopping_ai.settings import REPOSITORY_ROOT

PBIP = {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
    "version": "1.0",
    "artifacts": [{"report": {"path": "MallRevenue.Report"}}],
    "settings": {"enableAutoRecovery": True},
}

PBIR = {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
    "version": "4.0",
    "datasetReference": {"byPath": {"path": "../MallRevenue.SemanticModel"}},
}

PBISM = {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
    "version": "4.0",
    "settings": {},
}


def _write_json(path: Path, document: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
    path.write_text(content, encoding="utf-8", newline="\n")


def _write_tmdl(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\r\n")


def build_powerbi(root: Path | None = None) -> dict[str, int]:
    directory = (root or REPOSITORY_ROOT) / "powerbi"
    report_dir = directory / "MallRevenue.Report"
    model_dir = directory / "MallRevenue.SemanticModel"

    # Full regeneration: a page or table removed from the emitter must disappear from disk,
    # or pages.json and the folder listing drift apart and the gate reproves.
    for stale in (report_dir / "definition" / "pages", model_dir / "definition" / "tables"):
        if stale.exists():
            shutil.rmtree(stale)

    _write_json(directory / "MallRevenue.pbip", PBIP)
    _write_json(report_dir / "definition.pbir", PBIR)
    _write_json(model_dir / "definition.pbism", PBISM)

    files = report.report_files()
    for relative, document in files.items():
        _write_json(report_dir / "definition" / relative, document)
    resources = report.static_resources()
    for name, document in resources.items():
        _write_json(report_dir / "StaticResources" / "RegisteredResources" / name, document)

    definition = model_dir / "definition"
    _write_tmdl(definition / "database.tmdl", model.database_tmdl())
    _write_tmdl(definition / "model.tmdl", model.model_tmdl())
    _write_tmdl(definition / "expressions.tmdl", model.expressions_tmdl())
    _write_tmdl(definition / "relationships.tmdl", model.relationships_tmdl())
    tables = model.tables()
    for name, content in tables.items():
        _write_tmdl(definition / "tables" / f"{name}.tmdl", content)

    return {
        "report_files": len(files) + len(resources) + 2,
        "tmdl_files": len(tables) + 4,
        "visuals": sum(1 for path in files if path.endswith("visual.json")),
    }
