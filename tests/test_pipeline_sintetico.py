"""O substituto sintético é o único dado que um clone público tem.

Duas propriedades dele já se perderam em silêncio e ficaram commitadas:

* o fluxo passou a rampar junto com as vendas, a correlação agrupada foi para
  0.97 e o paradoxo de Simpson — a coisa que a EDA inteira discute — sumiu do
  arquivo;
* os níveis eram atribuídos na ordem do índice e `STORES` está em ordem
  alfabética, então o ranking de lojas saía perfeitamente alfabético.

Nenhuma das duas deixou nada vermelho. `check_structure` existe para que isso
não seja mais possível, e estes testes existem para provar que ele morde — um
portão que nunca disparou não é portão, é decoração.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.pipeline import generate_synthetic as gs
from src.pipeline.config import STORES, SYNTHETIC_FILE
from src.pipeline.ingest import read_raw


@pytest.fixture(scope="module")
def versionado() -> pd.DataFrame:
    """O CSV que está no repositório, lido pelo mesmo código do pipeline."""
    return read_raw(SYNTHETIC_FILE)


def test_o_arquivo_versionado_e_o_que_o_gerador_produz(tmp_path, versionado):
    """Sem isto, o CSV commitado pode divergir do gerador sem nada acusar."""
    destino = gs.write(gs.generate(gs.SEED), tmp_path / "novo.csv")
    assert destino.read_bytes() == SYNTHETIC_FILE.read_bytes()


def test_determinismo_byte_a_byte(tmp_path):
    """O docstring do módulo promete 'same seed, byte-identical output'."""
    a = gs.write(gs.generate(gs.SEED), tmp_path / "a.csv").read_bytes()
    b = gs.write(gs.generate(gs.SEED), tmp_path / "b.csv").read_bytes()
    assert a == b


def test_o_arquivo_versionado_ainda_tem_a_estrutura(versionado):
    gs.check_structure(versionado)


def test_o_ranking_nao_segue_o_nome(versionado):
    """Artefato 1. `STORES` é alfabético; o ranking não pode acompanhar."""
    m = gs._measure(versionado)
    assert abs(m["alpha_rho"]) <= 0.6, (
        f"ranking correlaciona {m['alpha_rho']:+.3f} com a ordem alfabética"
    )


def test_existe_uma_loja_de_alto_ticket_e_baixo_trafego(versionado):
    """Artefato 2. O caso mais informativo do painel real."""
    m = gs._measure(versionado)
    assert m["top_store"] == m["min_flow_store"]
    assert m["ticket_lead"] >= gs.TICKET_LEAD_MIN


def test_o_paradoxo_de_simpson_sobrevive(versionado):
    m = gs._measure(versionado)
    lo, hi = gs.POOLED_CORR_RANGE
    assert lo <= m["pooled"] <= hi
    assert m["within"] >= gs.WITHIN_CORR_MIN


# --- e agora a parte que prova que o portão dispara -------------------------


def test_o_portao_morde_se_o_ranking_voltar_a_ser_alfabetico(monkeypatch):
    """Reintroduz o artefato 1: perfil i para a i-ésima loja alfabética."""
    monkeypatch.setattr(gs, "_store_order", lambda seed: np.arange(len(STORES)))
    with pytest.raises(gs.StructureError, match="ordem alfabetica"):
        gs.generate(gs.SEED)


def test_o_portao_morde_sem_o_perfil_de_alto_ticket(monkeypatch):
    """Reintroduz o artefato 2: fluxo apenas permutado, sem outlier de ticket."""

    def sem_outlier() -> pd.DataFrame:
        n = len(STORES)
        vendas = 1000.0 * np.power(1.11, np.arange(n))
        fluxo = (5.0 * np.power(1.08, np.arange(n)))[[5, 8, 1, 2, 4, 3, 0, 9, 7, 6]]
        return pd.DataFrame(
            {
                "sales_base": vendas,
                "flow_base": fluxo,
                "rent_base": vendas * np.linspace(0.099, 0.072, n),
            }
        )

    monkeypatch.setattr(gs, "_profile_levels", sem_outlier)
    with pytest.raises(gs.StructureError, match="alto ticket e baixo trafego"):
        gs.generate(gs.SEED)


def test_o_portao_morde_se_o_paradoxo_de_simpson_sumir(monkeypatch):
    """Reintroduz o defeito de 0.97: fluxo rampando junto com as vendas."""

    def rampa_paralela() -> pd.DataFrame:
        n = len(STORES)
        vendas = 1000.0 * np.power(1.11, np.arange(n))
        return pd.DataFrame(
            {
                "sales_base": vendas,
                "flow_base": 5.0 * np.power(1.08, np.arange(n)),
                "rent_base": vendas * np.linspace(0.099, 0.072, n),
            }
        )

    monkeypatch.setattr(gs, "_profile_levels", rampa_paralela)
    with pytest.raises(gs.StructureError, match="AGRUPADA fora de"):
        gs.generate(gs.SEED)


def test_o_portao_morde_se_o_degrau_de_julho_mudar(monkeypatch):
    monkeypatch.setattr(gs, "RENT_STEP", 0.10)
    with pytest.raises(gs.StructureError, match="degrau contratual de julho"):
        gs.generate(gs.SEED)


def test_o_portao_morde_se_o_evento_passar_a_trazer_ticket(monkeypatch):
    """Fluxo sem sazonalidade: as vendas de nov/dez passam a vir do ticket."""
    monkeypatch.setattr(gs, "FLOW_INDEX", {k: 1.0 for k in gs.FLOW_INDEX})
    with pytest.raises(gs.StructureError, match="vendas por visitante indexada"):
        gs.generate(gs.SEED)
