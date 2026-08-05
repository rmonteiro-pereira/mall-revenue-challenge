"""Gates that run over the committed Power BI project, offline and without Desktop.

Three questions are asked, in order of how loudly they fail when the answer is wrong:

1. *Does Power BI Desktop even open this?* — every metadata file is validated against the schema
   it declares in its own first line, resolved from the vendored copies in ``schemas/``.
2. *Does every field the report plots exist in the model?* — a renamed measure with a forgotten
   visual is a blank rectangle on the page, never an error, and no schema catches it.
3. *Do the internal names agree?* — page order, active page, navigation targets, interaction
   targets and registered resources all point at names that have to exist somewhere else.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from jsonschema import Draft7Validator
from referencing import Registry, Resource
from referencing.exceptions import NoSuchResource

from shopping_ai.settings import REPOSITORY_ROOT

SCHEMA_ROOT = Path(__file__).resolve().parent / "schemas"
SCHEMA_URL_PREFIX = "https://developer.microsoft.com/json-schemas/"
METADATA_SUFFIXES = (".json", ".pbip", ".pbir", ".pbism")


class PowerBIIntegrityError(RuntimeError):
    pass


def _schema_path(url: str) -> Path:
    if not url.startswith(SCHEMA_URL_PREFIX):
        raise PowerBIIntegrityError(f"Schema URL outside the vendored namespace: {url}")
    return SCHEMA_ROOT / url[len(SCHEMA_URL_PREFIX) :]


def _retrieve(url: str) -> Resource:
    path = _schema_path(url)
    if not path.exists():
        # Positional: o attrs de `referencing` é embrulhado num decorador próprio e o
        # mypy não enxerga o __init__ sintetizado (ref é o único campo posicional).
        raise NoSuchResource(url)
    return Resource.from_contents(json.loads(path.read_text(encoding="utf-8-sig")))


_REGISTRY = Registry(retrieve=_retrieve)  # type: ignore[call-arg]


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:  # pragma: no cover - defensive
        raise PowerBIIntegrityError(f"Invalid JSON in {path}: {error}") from error


def _metadata_files(directory: Path) -> list[Path]:
    return sorted(
        path
        for path in directory.rglob("*")
        if path.is_file()
        and path.suffix in METADATA_SUFFIXES
        and "StaticResources" not in path.parts
    )


def _validate_schemas(directory: Path) -> int:
    checked = 0
    for path in _metadata_files(directory):
        document = _read_json(path)
        url = document.get("$schema") if isinstance(document, dict) else None
        if not url:
            raise PowerBIIntegrityError(f"Metadata file without a $schema declaration: {path}")
        schema_file = _schema_path(url)
        if not schema_file.exists():
            raise PowerBIIntegrityError(
                f"{path} declares {url}, which has no vendored copy under {SCHEMA_ROOT}. "
                "A $schema without a vendored copy is a failure, not 'nothing to validate'."
            )
        schema = json.loads(schema_file.read_text(encoding="utf-8-sig"))
        registry = _REGISTRY.with_resource(url, Resource.from_contents(schema))
        validator = Draft7Validator(schema, registry=registry)
        errors = sorted(validator.iter_errors(document), key=lambda error: list(error.path))
        if errors:
            first = errors[0]
            location = "/".join(str(part) for part in first.path) or "(root)"
            raise PowerBIIntegrityError(
                f"{path} fails its own schema at {location}: {first.message}"
            )
        checked += 1
    return checked


_TABLE = re.compile(r"^(?:/{3}.*\n)*table\s+(?P<name>'[^']+'|\S+)", re.MULTILINE)
_FIELD = re.compile(r"^\t(?P<kind>column|measure)\s+(?P<name>'[^']+'|[^\s=]+)", re.MULTILINE)


def _unquote(name: str) -> str:
    return name[1:-1] if name.startswith("'") and name.endswith("'") else name


def model_fields(model_directory: Path) -> dict[str, set[str]]:
    """Map every table in the TMDL to the columns and measures it declares."""
    fields: dict[str, set[str]] = {}
    for path in sorted((model_directory / "definition" / "tables").glob("*.tmdl")):
        text = path.read_text(encoding="utf-8")
        table = _TABLE.search(text)
        if not table:
            raise PowerBIIntegrityError(f"TMDL file without a table declaration: {path}")
        fields[_unquote(table.group("name"))] = {
            _unquote(field.group("name")) for field in _FIELD.finditer(text)
        }
    return fields


def _field_references(node: Any) -> Iterator[tuple[str, str]]:
    """Yield every (table, field) the report plots, wherever it appears in the visual JSON."""
    if isinstance(node, dict):
        for kind in ("Column", "Measure", "HierarchyLevel"):
            reference = node.get(kind)
            if isinstance(reference, dict) and "Property" in reference:
                source = reference.get("Expression", {}).get("SourceRef", {})
                if isinstance(source, dict) and "Entity" in source:
                    yield source["Entity"], reference["Property"]
        for value in node.values():
            yield from _field_references(value)
    elif isinstance(node, list):
        for value in node:
            yield from _field_references(value)


def _validate_field_references(report_directory: Path, model_directory: Path) -> int:
    fields = model_fields(model_directory)
    seen = 0
    for path in sorted(report_directory.rglob("visual.json")):
        for table, field in _field_references(_read_json(path)):
            seen += 1
            if table not in fields:
                raise PowerBIIntegrityError(f"{path} plots table '{table}', absent from the model.")
            if field not in fields[table]:
                raise PowerBIIntegrityError(
                    f"{path} plots '{table}'[{field}], absent from the model. "
                    "Renaming a measure without touching the visual leaves a blank rectangle, "
                    "never an error — this gate is the error."
                )
    return seen


def _visual_names(page_directory: Path) -> set[str]:
    return {
        _read_json(path)["name"]
        for path in sorted(page_directory.rglob("visual.json"))
    }


def _validate_internal_names(report_directory: Path) -> int:
    definition = report_directory / "definition"
    pages_directory = definition / "pages"
    metadata = _read_json(pages_directory / "pages.json")
    declared = list(metadata["pageOrder"])
    on_disk = sorted(path.name for path in pages_directory.iterdir() if path.is_dir())
    if sorted(declared) != on_disk:
        raise PowerBIIntegrityError(
            f"pages.json orders {sorted(declared)} but the folders on disk are {on_disk}."
        )
    if metadata.get("activePageName") not in declared:
        raise PowerBIIntegrityError("pages.json activates a page that is not in pageOrder.")

    report = _read_json(definition / "report.json")
    resources = {
        item["path"]
        for package in report.get("resourcePackages", [])
        for item in package["items"]
    }
    for relative in sorted(resources):
        target = report_directory / "StaticResources" / "RegisteredResources" / relative
        if not target.exists():
            raise PowerBIIntegrityError(f"report.json registers {relative}, which is not on disk.")

    checks = 0
    for name in declared:
        page_directory = pages_directory / name
        page = _read_json(page_directory / "page.json")
        if page["name"] != name:
            raise PowerBIIntegrityError(f"{page_directory} holds a page named '{page['name']}'.")
        names = _visual_names(page_directory)
        for interaction in page.get("visualInteractions", []):
            for role in ("source", "target"):
                if interaction[f"{role}Visual"] not in names:
                    raise PowerBIIntegrityError(
                        f"Page '{name}' sets an interaction on '{interaction[f'{role}Visual']}', "
                        "which is not a visual on that page."
                    )
                checks += 1
        for path in sorted(page_directory.rglob("visual.json")):
            visual = _read_json(path)
            if visual["name"] != path.parent.name:
                raise PowerBIIntegrityError(
                    f"{path} declares '{visual['name']}' but lives in '{path.parent.name}'."
                )
            for target in _navigation_targets(visual):
                if target not in declared:
                    raise PowerBIIntegrityError(f"{path} navigates to an absent page '{target}'.")
                checks += 1
    return checks


def _navigation_targets(node: Any) -> Iterator[str]:
    if isinstance(node, dict):
        if "navigationSection" in node:
            literal = node["navigationSection"].get("expr", {}).get("Literal", {}).get("Value")
            if isinstance(literal, str):
                yield literal.strip("'")
        for value in node.values():
            yield from _navigation_targets(value)
    elif isinstance(node, list):
        for value in node:
            yield from _navigation_targets(value)


def _validate_tmdl_line_endings(model_directory: Path) -> int:
    files = sorted(model_directory.rglob("*.tmdl"))
    for path in files:
        content = path.read_bytes()
        if b"\n" in content.replace(b"\r\n", b""):
            raise PowerBIIntegrityError(f"TMDL file must use CRLF line endings: {path}")
    return len(files)


def verify_powerbi(root: Path | None = None) -> dict[str, int]:
    directory = (root or REPOSITORY_ROOT) / "powerbi"
    projects = list(directory.glob("*.pbip"))
    if not projects:
        raise PowerBIIntegrityError("No Power BI project file was found.")
    report = directory / "MallRevenue.Report"
    model = directory / "MallRevenue.SemanticModel"
    return {
        "projects": len(projects),
        "schema_validated_files": _validate_schemas(directory),
        "field_references": _validate_field_references(report, model),
        "name_references": _validate_internal_names(report),
        "tmdl_files": _validate_tmdl_line_endings(model),
    }
