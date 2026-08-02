"""Provenance must distinguish the two runs — that is the whole point.

docs/_processo/PROVENIENCIA-PENDENTE.md: `fonte_dos_dados` used to read
`data/processed/fato_loja_mes.csv` whether the pipeline ran over the employer's
base or over the synthetic stand-in, so the two runs were indistinguishable on
paper. These tests pin the behaviour that fixes it, including the case that
matters most: when CH-1's label file is missing, the answer is "desconhecido"
stated out loud — never a guess.
"""

from __future__ import annotations

import json

import pytest

from src.analysis import proveniencia as prov

FONTE_PROCESSED = "data/processed/fato_loja_mes.csv"
FONTE_RAW = "data/raw/base_shopping.csv (fallback, CH-1 ainda não entregou)"


@pytest.fixture
def fonte_json(tmp_path, monkeypatch):
    """Redirect the label file to a temp path so tests never touch CH-1's dir."""
    alvo = tmp_path / "_fonte.json"
    monkeypatch.setattr(prov, "FONTE_JSON", alvo)
    return alvo


def _escrever(alvo, dados: dict) -> None:
    alvo.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


# --------------------------------------------------------------- o buraco em si

def test_rotulos_diferentes_distinguem_as_execucoes(fonte_json):
    """The bug: both runs used to produce the same fonte_dos_dados."""
    _escrever(fonte_json, {"rotulo": "empregador", "caminho": "data/raw/base_shopping.csv"})
    real = prov.resolver(FONTE_PROCESSED)

    _escrever(fonte_json, {"rotulo": "sintetico", "caminho": "data/synthetic/x.csv"})
    sintetico = prov.resolver(FONTE_PROCESSED)

    assert real["rotulo"] == "empregador"
    assert sintetico["rotulo"] == "sintetico"
    assert real["descricao"] != sintetico["descricao"]
    # The field a reader actually sees must differ between the two runs.
    assert prov.uma_linha(real) != prov.uma_linha(sintetico)


def test_so_a_execucao_do_empregador_carrega_o_aviso_de_reproducao(fonte_json):
    _escrever(fonte_json, {"rotulo": "empregador"})
    assert "aviso_reproducao" in prov.resolver(FONTE_PROCESSED)

    _escrever(fonte_json, {"rotulo": "sintetico"})
    assert "aviso_reproducao" not in prov.resolver(FONTE_PROCESSED)


def test_e_sintetico_identifica_a_execucao_publica(fonte_json):
    _escrever(fonte_json, {"rotulo": "sintetico"})
    assert prov.e_sintetico(prov.resolver(FONTE_PROCESSED)) is True

    _escrever(fonte_json, {"rotulo": "empregador"})
    assert prov.e_sintetico(prov.resolver(FONTE_PROCESSED)) is False


# ------------------------------------------------- degradar alto, nunca adivinhar

def test_sem_arquivo_de_rotulo_admite_que_nao_sabe(fonte_json):
    assert not fonte_json.exists()
    bloco = prov.resolver(FONTE_PROCESSED)

    assert bloco["rotulo"] == "desconhecido"
    assert "problema" in bloco, "a falta do rótulo precisa aparecer, não sumir"
    assert "_fonte.json" in bloco["problema"]


def test_rotulo_irreconhecivel_nao_vira_palpite(fonte_json):
    _escrever(fonte_json, {"rotulo": "producao"})
    bloco = prov.resolver(FONTE_PROCESSED)

    assert bloco["rotulo"] == "desconhecido"
    assert "producao" in bloco["problema"]


def test_json_corrompido_nao_derruba_o_pipeline(fonte_json):
    fonte_json.write_text("{ nao e json", encoding="utf-8")
    bloco = prov.resolver(FONTE_PROCESSED)

    assert bloco["rotulo"] == "desconhecido"
    assert "problema" in bloco


def test_ler_o_csv_do_empregador_direto_dispensa_a_ch1(fonte_json):
    """CH-2's prototype fallback opens the employer's file itself."""
    bloco = prov.resolver(FONTE_RAW)

    assert bloco["rotulo"] == "empregador"
    assert "problema" not in bloco
    assert "análise" in bloco["declarado_por"]


# ---------------------------------------------------------- o hash como fallback

def test_hash_distingue_execucoes_mesmo_sem_rotulo(fonte_json, tmp_path, monkeypatch):
    """Even with no label, the fingerprint separates the runs.

    Builds its own tables instead of reading data/processed/, which is
    gitignored and therefore absent in a clean clone — the very situation this
    provenance work is about. A test that needs the employer's data to pass
    would fail for exactly the reader we are trying to serve.
    """
    tabela = tmp_path / "fato_loja_mes.csv"
    monkeypatch.setattr(prov, "FATO_LOJA_MES", tabela)

    tabela.write_text("loja,vendas_m2\nModa Viva,1000.00\n", encoding="utf-8")
    empregador = prov.resolver(FONTE_PROCESSED)

    tabela.write_text("loja,vendas_m2\nModa Viva,1001.00\n", encoding="utf-8")
    sintetico = prov.resolver(FONTE_PROCESSED)

    assert empregador["rotulo"] == "desconhecido"
    assert empregador["hash_tabela_analitica"].startswith("sha256:")
    assert (
        empregador["hash_tabela_analitica"] != sintetico["hash_tabela_analitica"]
    ), "fontes diferentes têm de gerar hashes diferentes — é o que sobra sem rótulo"


def test_tabela_ausente_nao_derruba_nada(fonte_json, tmp_path, monkeypatch):
    """A clean clone has no data/processed/ — degrade, do not crash."""
    monkeypatch.setattr(prov, "FATO_LOJA_MES", tmp_path / "nao_existe.csv")
    bloco = prov.resolver(FONTE_PROCESSED)

    assert bloco["hash_tabela_analitica"] is None
    assert bloco["rotulo"] == "desconhecido"
    assert prov.uma_linha(bloco)  # a frase ainda sai


@pytest.mark.parametrize("chave", ["rotulo", "rótulo", "label", "fonte"])
def test_aceita_as_grafias_plausiveis_da_chave(fonte_json, chave):
    """The key name was not settled when this was written."""
    _escrever(fonte_json, {chave: "sintetico"})
    assert prov.resolver(FONTE_PROCESSED)["rotulo"] == "sintetico"


# ------------------------------------------------ o arquivo que a CH-1 entregou

# Copied verbatim from data/processed/_fonte.json. The first version of this
# module missed `arquivo_origem` — the tolerance covered six spellings and not
# the one that shipped — so the real shape is pinned here.
FONTE_CH1 = {
    "rotulo": "empregador",
    "nota": (
        "Apurado sobre a base fornecida pelo empregador. Uma reprodução pública "
        "roda sobre o substituto sintético e produz valores próximos, não idênticos."
    ),
    "arquivo_origem": "data/raw/base_shopping.csv",
    "sha256": "b6510f5c69c45976dca5c1b682d5be51c9a28d42eb2ffeda01cf136f9460cc1e",
    "linhas": 120,
    "gerado_em": "2026-07-31T23:11:13+00:00",
    "aviso": "Nao propague 'gerado_em' ...",
}


def test_le_todos_os_campos_que_a_ch1_entrega(fonte_json):
    _escrever(fonte_json, FONTE_CH1)
    bloco = prov.resolver(FONTE_PROCESSED, n_linhas=120)

    assert bloco["rotulo"] == "empregador"
    assert bloco["origem"] == "data/raw/base_shopping.csv"
    assert bloco["hash_origem"] == FONTE_CH1["sha256"]
    assert bloco["descricao"] == FONTE_CH1["nota"]
    assert bloco["descricao_por"] == "fundação, campo 'nota'"
    assert bloco["linhas_conferidas"] == 120
    assert "problema" not in bloco


def test_gerado_em_nao_vaza_para_os_reports(fonte_json):
    """CH-1 asks for this explicitly: it would churn on every run."""
    _escrever(fonte_json, FONTE_CH1)
    bloco = prov.resolver(FONTE_PROCESSED, n_linhas=120)

    # Check keys, not a substring of the whole blob: pytest names its tmp dir
    # after the test, so "gerado_em" appears inside the path recorded in
    # `declarado_por` and a naive `in` check fails on its own fixture.
    for proibido in prov._NAO_PROPAGAR:
        assert proibido not in bloco

    # What actually matters: the timestamp value must not travel.
    assert FONTE_CH1["gerado_em"] not in json.dumps(bloco, ensure_ascii=False)


def test_resolver_e_reproduzivel(fonte_json):
    """Same inputs, byte-identical block — reports/*.json must not churn."""
    _escrever(fonte_json, FONTE_CH1)
    a = prov.resolver(FONTE_PROCESSED, n_linhas=120)
    b = prov.resolver(FONTE_PROCESSED, n_linhas=120)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def test_contagem_de_linhas_divergente_e_denunciada(fonte_json):
    """The label must describe the same run as the numbers."""
    _escrever(fonte_json, FONTE_CH1)
    bloco = prov.resolver(FONTE_PROCESSED, n_linhas=119)

    assert "problema" in bloco
    assert "119" in bloco["problema"] and "120" in bloco["problema"]


def test_nota_da_ch1_nao_duplica_o_aviso_de_reproducao(fonte_json):
    _escrever(fonte_json, FONTE_CH1)
    linha = prov.uma_linha(prov.resolver(FONTE_PROCESSED, n_linhas=120))

    assert linha.lower().count("sintétic") == 1, "o aviso não pode sair duas vezes"
