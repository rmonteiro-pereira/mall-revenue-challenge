"""Só o que é comprovadamente sintético pode tocar `docs/`.

CONTRATO-ISSUES #23. `run_all` roteava por `rotulo == "empregador"`, então **qualquer outro**
rótulo caía em `docs/` — inclusive `desconhecido`, que é exatamente o que a proveniência devolve
quando o `_fonte.json` some, está ilegível, ou traz um rótulo irreconhecível. Nesses casos os
números em memória são os de `data/processed/`, que numa máquina com `data/raw/` são os do
empregador: o render ia para um arquivo versionado.

O `git diff --exit-code` do CI pegaria depois. "Depois" aqui significa com os números já no
histórico do remoto — por isso o conserto é na condição, e não em mais um detector.

A condição certa é a negativa, e a diferença entre as duas só aparece nos rótulos que não são
nenhum dos dois esperados. É isso que estes testes fixam.
"""

from __future__ import annotations

import json

import pytest

from src.analysis import io as paths, proveniencia as prov
from src.analysis.run_all import destinos

DOCS = {paths.MODEL_CARD_MD, paths.ANALISE_MD}


def _vai_para_docs(bloco: dict) -> bool:
    card, analise, _ = destinos(bloco)
    return card in DOCS or analise in DOCS


# ------------------------------------------------- os dois casos que já funcionavam

def test_sintetico_vai_para_docs():
    """O render público é o único que pode ficar versionado."""
    card, analise, aviso = destinos({"rotulo": "sintetico"})
    assert (card, analise) == (paths.MODEL_CARD_MD, paths.ANALISE_MD)
    assert aviso is None, "o caminho normal não precisa avisar nada"


def test_empregador_vai_para_a_entrega():
    assert not _vai_para_docs({"rotulo": "empregador"})


# ------------------------------------------------------------------ o buraco em si

@pytest.mark.parametrize("rotulo", [
    "desconhecido",   # _fonte.json ausente, ilegível, ou com rótulo irreconhecível
    "producao",       # rótulo que a CH-1 não reconhece
    "real",
    "",
    None,
])
def test_rotulo_que_nao_e_sintetico_nunca_toca_docs(rotulo):
    """O defeito: `== "empregador"` mandava todos estes para `docs/`."""
    assert not _vai_para_docs({"rotulo": rotulo}), \
        f"rótulo {rotulo!r} não é comprovadamente sintético e não pode virar arquivo versionado"


def test_bloco_sem_rotulo_nenhum_nao_toca_docs():
    """Nem `.get` devolvendo None pode virar permissão."""
    assert not _vai_para_docs({})


def test_o_desvio_avisa_em_voz_alta():
    """Um desvio silencioso vira 'por que docs/ não mudou?' três semanas depois."""
    _, _, aviso = destinos({"rotulo": "desconhecido"})
    assert aviso and "desconhecido" in aviso and "entrega" in aviso


# ------------------------------------- o cenário do revisor, ponta a ponta na proveniência

def test_fonte_json_apagado_roteia_para_a_entrega(tmp_path, monkeypatch):
    """Reprodução do que o revisor fez: apagar o `_fonte.json` e rodar.

    Vai pela `resolver()` de verdade em vez de um dict escrito à mão — é o acoplamento que
    importa, e um dict à mão passaria mesmo se a proveniência mudasse o nome do rótulo.
    """
    monkeypatch.setattr(prov, "FONTE_JSON", tmp_path / "_fonte.json")   # não existe
    bloco = prov.resolver("data/processed/fato_loja_mes.csv", n_linhas=120)

    assert bloco["rotulo"] == "desconhecido"
    assert not _vai_para_docs(bloco), "com o rótulo perdido, o render não pode ir para docs/"


def test_fonte_json_corrompido_roteia_para_a_entrega(tmp_path, monkeypatch):
    alvo = tmp_path / "_fonte.json"
    alvo.write_text("{ nao e json", encoding="utf-8")
    monkeypatch.setattr(prov, "FONTE_JSON", alvo)

    assert not _vai_para_docs(prov.resolver("data/processed/fato_loja_mes.csv"))


def test_fonte_json_sintetico_da_ch1_libera_docs(tmp_path, monkeypatch):
    """O contrapositivo. Sem ele, `destinos` poderia mandar TUDO para a entrega e passar."""
    alvo = tmp_path / "_fonte.json"
    alvo.write_text(json.dumps({"rotulo": "sintetico", "caminho": "data/synthetic/x.csv"}),
                    encoding="utf-8")
    monkeypatch.setattr(prov, "FONTE_JSON", alvo)

    assert _vai_para_docs(prov.resolver("data/processed/fato_loja_mes.csv"))
