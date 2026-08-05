"""The Power BI delivery is text: these tests keep it valid, coherent and machine-emitted."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from shopping_ai.powerbi import PowerBIIntegrityError, build_powerbi, verify_powerbi
from shopping_ai.powerbi.verify import SCHEMA_ROOT, SCHEMA_URL_PREFIX, model_fields
from shopping_ai.settings import REPOSITORY_ROOT

POWERBI = REPOSITORY_ROOT / "powerbi"


def test_verify_passes_and_covers_every_gate() -> None:
    result = verify_powerbi()
    assert result["projects"] == 1
    assert result["schema_validated_files"] >= 80
    assert result["field_references"] >= 90
    assert result["name_references"] >= 6
    assert result["tmdl_files"] == 15


def test_build_reemits_exactly_what_is_committed(tmp_path: Path) -> None:
    """A hand edit to powerbi/** must not survive: the fix belongs in the emitter."""
    build_powerbi(tmp_path)
    generated = sorted(
        path.relative_to(tmp_path / "powerbi")
        for path in (tmp_path / "powerbi").rglob("*")
        if path.is_file()
    )
    for relative in generated:
        expected = (tmp_path / "powerbi" / relative).read_bytes()
        committed = (POWERBI / relative).read_bytes()
        assert committed == expected, f"powerbi/{relative} diverges from the emitter output"
    # And nothing the emitter owns exists only on disk: a file added by hand under definition/
    # would escape regeneration and drift silently.
    for owned in ("MallRevenue.Report/definition", "MallRevenue.SemanticModel/definition"):
        on_disk = {
            path.relative_to(POWERBI) for path in (POWERBI / owned).rglob("*") if path.is_file()
        }
        emitted = {
            relative for relative in generated if relative.as_posix().startswith(f"{owned}/")
        }
        assert on_disk == emitted


def test_every_vendored_schema_sits_under_its_own_url_path() -> None:
    for path in sorted(SCHEMA_ROOT.rglob("schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8-sig"))
        relative = path.relative_to(SCHEMA_ROOT).as_posix()
        assert schema["$id"] == f"{SCHEMA_URL_PREFIX}{relative}", relative


def test_model_fields_reads_all_eleven_tables() -> None:
    fields = model_fields(POWERBI / "MallRevenue.SemanticModel")
    assert set(fields) == {
        "lojas",
        "meses",
        "metricas",
        "previsao",
        "cenario",
        "validacao",
        "modelos",
        "holdout",
        "pca_cargas",
        "pca_variancia",
        "pca_diagnostico",
    }
    assert "Vendas por m2 media" in fields["metricas"]
    assert "Linha previsao" in fields["previsao"]
    assert "MAE do holdout" in fields["holdout"]


def test_field_reference_gate_bites_on_a_renamed_measure(tmp_path: Path) -> None:
    """The failure this gate exists for is silent in Desktop: a blank visual, never an error."""
    shutil.copytree(POWERBI, tmp_path / "powerbi")
    visuals = tmp_path / "powerbi/MallRevenue.Report/definition/pages/visaoExecutiva/visuals"
    target = visuals / "p1CardVendas/visual.json"
    content = target.read_text(encoding="utf-8")
    assert "Vendas por m2 media" in content
    target.write_text(
        content.replace("Vendas por m2 media", "Medida renomeada e esquecida"), encoding="utf-8"
    )
    with pytest.raises(PowerBIIntegrityError, match="Medida renomeada e esquecida"):
        verify_powerbi(tmp_path)


def test_navigation_gate_bites_on_an_absent_page(tmp_path: Path) -> None:
    shutil.copytree(POWERBI, tmp_path / "powerbi")
    target = (
        tmp_path
        / "powerbi/MallRevenue.Report/definition/pages/visaoExecutiva/visuals/p1Botao1/visual.json"
    )
    content = target.read_text(encoding="utf-8")
    assert "estruturaPca" in content
    target.write_text(content.replace("'estruturaPca'", "'paginaFantasma'"), encoding="utf-8")
    with pytest.raises(PowerBIIntegrityError, match="paginaFantasma"):
        verify_powerbi(tmp_path)


def test_forecast_and_scenario_measures_come_from_support_data_not_dax() -> None:
    """No model coefficient may live in DAX: the forecast table only aggregates exported rows."""
    previsao = (POWERBI / "MallRevenue.SemanticModel/definition/tables/previsao.tmdl").read_text(
        encoding="utf-8"
    )
    assert "dados_apoio" in previsao
    cenario = (POWERBI / "MallRevenue.SemanticModel/definition/tables/cenario.tmdl").read_text(
        encoding="utf-8"
    )
    assert "dados_apoio" in cenario
