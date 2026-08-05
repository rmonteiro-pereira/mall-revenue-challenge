"""O slide promete que nenhum número é digitado: estes testes cobram a promessa.

Cada asserção deriva o texto esperado DOS artefatos de ``reports/`` (gerados por
``scripts/gera_relatorios_slide.py``) e exige que ele apareça em ``slides/slide.html``.
Se o gerador rodar sobre dados novos e o slide ficar para trás, isto quebra.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SLIDE = (ROOT / "slides" / "slide.html").read_text(encoding="utf-8")


def _report(name: str) -> dict:
    return json.loads((ROOT / "reports" / name).read_text(encoding="utf-8"))


def _pt(value: float, digits: int) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


@pytest.fixture(scope="module")
def diagnostico() -> dict:
    return _report("diagnostico_aluguel.json")


@pytest.fixture(scope="module")
def insights() -> dict:
    return _report("insights.json")


@pytest.fixture(scope="module")
def elasticidade() -> dict:
    return _report("modelo_elasticidade.json")


def test_razao_aluguel_vendas_e_faixa(diagnostico: dict) -> None:
    motivo = diagnostico["motivos"][1]
    media = motivo["media_simples_das_lojas_pct"]
    faixa = motivo["faixa_pct"]
    assert f"<b>{_pt(media, 1)}%</b>" in SLIDE
    assert f"faixa {_pt(faixa[0], 1)}%–{_pt(faixa[1], 1)}%" in SLIDE
    assert f"cv {_pt(motivo['cv_medio_da_razao_dentro_da_loja'], 2)}" in SLIDE


def test_acao_usa_o_nowcast_oficial(insights: dict) -> None:
    nowcast = insights["cenario_marco"]["nowcast_oficial"]
    assert f"<b>+{_pt(nowcast['ganho_vendas_pct_media_das_lojas'], 1)}%</b>" in SLIDE
    assert f"R$ {_pt(nowcast['ganho_r$_por_m2_medio'], 1)}" in SLIDE
    # O número exploratório da elasticidade não pode voltar a ser a manchete da ação.
    grade10 = insights["cenario_marco"]["leitura_exploratoria_elasticidade"]["grade"][1]
    assert f"+{_pt(grade10['ganho_vendas_pct'], 1)}%</b> de vendas" not in SLIDE


def test_elasticidade_aparece_como_exploratoria(elasticidade: dict) -> None:
    assert f"<b>≈ {_pt(elasticidade['elasticidade'], 2)}</b>" in SLIDE
    assert "exploratória" in SLIDE


def test_marco_contra_a_media_do_ano(insights: dict) -> None:
    marco = insights["perfil_mensal"]["3"]
    vendas = 100 * (1 - marco["indice_vendas"])
    fluxo = 100 * (1 - marco["indice_fluxo"])
    assert f"−{_pt(vendas, 1)}%" in SLIDE
    assert f"−{_pt(fluxo, 1)}%" in SLIDE


def test_correlacoes_do_diagnostico(diagnostico: dict) -> None:
    calendario = diagnostico["motivos"][2]
    assert f"r = <b>{_pt(calendario['corr_within_demeanado'], 2)}</b>" in SLIDE
    assert f"<b>{_pt(calendario['corr_within_removendo_o_semestre'], 2)}</b>" in SLIDE


def test_vendas_por_visitante_nos_picos(insights: dict) -> None:
    for mes in ("11", "12"):
        indice = insights["perfil_mensal"][mes]["indice_vendas_por_visitante"]
        assert f"<b>{_pt(indice, 3)}</b>" in SLIDE


def test_faixa_de_correlacao_por_loja(elasticidade: dict) -> None:
    baixo, alto = elasticidade["corr_por_loja_faixa"]
    assert f"<b>{_pt(baixo, 2)}</b>" in SLIDE
    assert f"<b>{_pt(alto, 2)}</b>" in SLIDE


def test_procedencia_cita_o_gerador() -> None:
    assert "scripts/gera_relatorios_slide.py" in SLIDE
    assert "data/processed/_fonte.json" in SLIDE


def test_sem_mecanismo_contratual_inventado() -> None:
    for termo in ("repactuação", "passam a sustentar", "por contrato"):
        assert termo not in SLIDE, f"linguagem contratual não sustentada pela base: {termo!r}"
    assert "relação descritiva" in SLIDE
