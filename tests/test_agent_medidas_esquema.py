"""Testes da distinção entre `content` vazio e `content` malformado.

Os dois vinham marcados como "json invalido", e essa fusão custou caro: a bateria
de 02/08 acumulou 308 ocorrências em quatro modelos e a investigação travou aqui —
sem separar as causas, duas explicações minhas foram publicadas e depois derrubadas
por medição. Um rótulo que agrega causas diferentes não é diagnóstico, é ruído com
aparência de dado.
"""

from __future__ import annotations

from src.agent import tools
from src.agent.medidas import validar_gramatica

FERRAMENTAS = tools.ESPECIFICACOES


def test_content_vazio_tem_rotulo_proprio():
    for vazio in ("", "   ", "\n\t "):
        ok, erro = validar_gramatica(vazio, FERRAMENTAS)
        assert ok is False
        assert erro == "content vazio", f"para {vazio!r}"


def test_malformado_nao_se_confunde_com_vazio():
    ok, erro = validar_gramatica("isto nao e json", FERRAMENTAS)
    assert ok is False
    assert erro.startswith("json invalido")
    assert "content vazio" not in erro


def test_malformado_carrega_o_trecho_cru():
    """`json invalido` sozinho não deixa distinguir prosa de JSON truncado."""
    ok, erro = validar_gramatica('{"acao":"chamar_ferram', FERRAMENTAS)
    assert ok is False
    assert '{"acao":"chamar_ferram' in erro


def test_decisao_valida_continua_passando():
    ok, erro = validar_gramatica(
        '{"acao":"responder","resposta":"tudo certo"}', FERRAMENTAS)
    assert ok is True and erro == ""


def test_json_valido_que_viola_o_esquema_nao_vira_json_invalido():
    """Forma certa e conteúdo errado é outra falha, e tem de continuar separada."""
    ok, erro = validar_gramatica('{"acao":"voar"}', FERRAMENTAS)
    assert ok is False
    assert "json invalido" not in erro and "content vazio" not in erro
