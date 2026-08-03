"""Read-only integrity checks for the migrated Power BI project."""

from __future__ import annotations

import json
from pathlib import Path

from shopping_ai.settings import REPOSITORY_ROOT


class PowerBIIntegrityError(RuntimeError):
    pass


def verify_powerbi(root: Path | None = None) -> dict[str, int]:
    directory = (root or REPOSITORY_ROOT) / "powerbi"
    required = list(directory.glob("*.pbip"))
    if not required:
        raise PowerBIIntegrityError("No Power BI project file was found.")
    json_files = list(directory.rglob("*.json"))
    for path in json_files:
        json.loads(path.read_text(encoding="utf-8-sig"))
    tmdl_files = list(directory.rglob("*.tmdl"))
    for path in tmdl_files:
        content = path.read_bytes()
        if b"\n" in content.replace(b"\r\n", b""):
            raise PowerBIIntegrityError(f"TMDL file must use CRLF line endings: {path}")
    return {"projects": len(required), "json_files": len(json_files), "tmdl_files": len(tmdl_files)}
