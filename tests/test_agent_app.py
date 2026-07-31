"""Fumaça da demo em Streamlit.

A demo é o entregável cobrado no enunciado; um erro de render descoberto ao vivo na
entrevista é o pior momento possível. Este teste executa o script de verdade.
"""

from __future__ import annotations

import pytest

pytest.importorskip("streamlit")

from streamlit.testing.v1 import AppTest  # noqa: E402

APP = "src/agent/app.py"


@pytest.fixture(scope="module")
def app() -> AppTest:
    return AppTest.from_file(APP, default_timeout=90).run()


def test_app_renderiza_sem_excecao(app):
    assert not app.exception, [e.value for e in app.exception]
    assert "Agente do Shopping" in [t.value for t in app.title]


def test_barra_lateral_tem_o_roteiro(app):
    """5 botões do roteiro + 'limpar conversa'."""
    assert len(app.sidebar.button) == 6


def test_botao_do_evento_responde_com_o_confundimento():
    at = AppTest.from_file(APP, default_timeout=90).run()
    at.sidebar.button[3].click().run()          # 4. evento
    assert not at.exception, [e.value for e in at.exception]
    textos = [m.markdown[0].value for m in at.chat_message if m.markdown]
    assert any("colineares" in t for t in textos)


def test_violacao_plantada_aparece_bloqueada_na_interface():
    at = AppTest.from_file(APP, default_timeout=90).run()
    at.sidebar.checkbox[1].set_value(True).run()   # "Plantar violação"
    at.sidebar.button[3].click().run()
    assert not at.exception, [e.value for e in at.exception]
    erros = " ".join(e.value for e in at.error)
    assert "BLOQUEADO" in erros or "bloqueada" in erros
