"""O slide promete números verificados automaticamente: estes testes são a verificação.

Cada asserção deriva o texto esperado DOS artefatos de ``reports/`` (gerados por
``scripts/gera_relatorios_slide.py``) e exige que ele apareça na SEÇÃO certa de
``slides/slide.html`` — rail, gráficos, beats ou ação — para que um número igual em
outro canto do arquivo não mascare um slide desatualizado.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SLIDE = (ROOT / "slides" / "slide.html").read_text(encoding="utf-8")


def _section(start: str, end: str) -> str:
    match = re.search(re.escape(start) + r"(.*?)" + re.escape(end), SLIDE, re.DOTALL)
    assert match, f"seção não encontrada entre {start!r} e {end!r}"
    return match.group(0)


RAIL = _section('<aside class="rail">', "</aside>")
CHARTS = _section('<div class="charts">', '<div class="beats">')
BEATS = _section('<div class="beats">', '<div class="action">')
ACTION = _section('<div class="action">', "</body>")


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
    assert f"<p class=\"value\">{_pt(media, 1)}%</p>" in RAIL
    assert f"faixa {_pt(faixa[0], 1)}%–{_pt(faixa[1], 1)}%" in RAIL
    assert f"cv {_pt(motivo['cv_medio_da_razao_dentro_da_loja'], 2)}" in RAIL


def test_acao_usa_o_nowcast_oficial(insights: dict) -> None:
    nowcast = insights["cenario_marco"]["nowcast_oficial"]
    ganho = nowcast["ganho_vendas_pct_media_das_lojas"]
    assert f"<b>+{_pt(ganho, 1)}%</b>" in ACTION
    assert f"R$ {_pt(nowcast['ganho_r$_por_m2_medio'], 1)}" in ACTION
    assert f"<p class=\"value\">+{_pt(ganho, 1)}%</p>" in RAIL
    # O número exploratório da elasticidade não pode voltar a ser a manchete da ação.
    grade10 = insights["cenario_marco"]["leitura_exploratoria_elasticidade"]["grade"][1]
    assert f"+{_pt(grade10['ganho_vendas_pct'], 1)}%</b> de vendas" not in ACTION


def test_elasticidade_aparece_como_exploratoria(elasticidade: dict) -> None:
    assert f"<b>≈ {_pt(elasticidade['elasticidade'], 2)}</b>" in BEATS
    assert "exploratória" in BEATS


def test_marco_contra_a_media_do_ano(insights: dict) -> None:
    marco = insights["perfil_mensal"]["3"]
    vendas = 100 * (1 - marco["indice_vendas"])
    fluxo = 100 * (1 - marco["indice_fluxo"])
    for trecho in (RAIL, BEATS):
        assert f"−{_pt(vendas, 1)}%" in trecho
        assert f"−{_pt(fluxo, 1)}%" in trecho


def test_correlacoes_do_diagnostico(diagnostico: dict) -> None:
    calendario = diagnostico["motivos"][2]
    assert f"r = <b>{_pt(calendario['corr_within_demeanado'], 2)}</b>" in BEATS
    assert f"<b>{_pt(calendario['corr_within_removendo_o_semestre'], 2)}</b>" in BEATS


def test_grafico_usa_o_mesmo_estimador_desmediado(diagnostico: dict) -> None:
    """As barras do gráfico e o texto do beat 2 citam o MESMO par de estimadores."""
    aluguel = diagnostico["correlacoes"]["vendas_m2~aluguel_m2"]
    fluxo = diagnostico["correlacoes"]["vendas_m2~fluxo_mil"]
    for valor in (
        aluguel["agrupada"],
        aluguel["within_demeanado"],
        fluxo["agrupada"],
        fluxo["within_demeanado"],
    ):
        assert f">{_pt(valor, 2)}</text>" in CHARTS
    assert "desmediado por loja" in CHARTS


def test_vendas_por_visitante_nos_picos(insights: dict) -> None:
    for mes in ("11", "12"):
        indice = insights["perfil_mensal"][mes]["indice_vendas_por_visitante"]
        assert f"<b>{_pt(indice, 3)}</b>" in BEATS


def test_faixa_de_correlacao_por_loja(elasticidade: dict) -> None:
    baixo, alto = elasticidade["corr_por_loja_faixa"]
    assert f"<b>{_pt(baixo, 2)}</b>" in BEATS
    assert f"<b>{_pt(alto, 2)}</b>" in BEATS


def test_procedencia_cita_o_gerador() -> None:
    assert "scripts/gera_relatorios_slide.py" in RAIL
    assert "data/processed/_fonte.json" in RAIL


def test_sem_mecanismo_contratual_inventado() -> None:
    for termo in ("repactuação", "passam a sustentar", "por contrato"):
        assert termo not in SLIDE, f"linguagem contratual não sustentada pela base: {termo!r}"
    assert "relação descritiva" in SLIDE
