"""Testes do verificador de proveniência numérica (camada 3)."""

from __future__ import annotations

import pytest

from src.agent.guardrail import (VerificadorProveniencia, coletar_permitidos,
                                 extrair_numerais)


@pytest.mark.parametrize("texto,esperado", [
    ("1.422,38", 1422.38),      # pt-BR
    ("1,422.38", 1422.38),      # en-US
    ("0,93", 0.93),
    ("34,9%", 34.9),
    ("-17,1", -17.1),
    ("+15", 15.0),
    ("120", 120.0),
])
def test_leitura_de_formatos(texto, esperado):
    numerais = extrair_numerais(texto)
    assert numerais, f"nada extraído de {texto!r}"
    assert any(abs(v - esperado) < 1e-9 for v, _ in numerais[0].leituras)


def test_token_ambiguo_admite_as_duas_leituras():
    """'1.422' pode ser mil-e-quatrocentos (pt-BR) ou um-vírgula-quatro (en-US)."""
    (n,) = extrair_numerais("1.422")
    valores = {v for v, _ in n.leituras}
    assert 1422.0 in valores and 1.422 in valores


def test_ignora_numero_colado_em_palavra():
    """'PC1', 'ic95' e 'm²' não são afirmações numéricas."""
    assert extrair_numerais("O PC1 do ic95 em m² e R²") == []


def test_ignora_marcador_de_lista():
    texto = "1. primeiro item\n2. segundo item"
    assert extrair_numerais(texto) == []


def test_coleta_numeros_dentro_de_strings():
    """As ressalvas citam números; o agente tem o direito de repeti-los."""
    payload = {"ressalvas": ["degrau contratual de +3.43% em julho"]}
    assert 3.43 in coletar_permitidos(payload)


def test_coleta_numeros_de_chaves():
    """multiplicadores_mes usa o número do mês como chave."""
    assert 12.0 in coletar_permitidos({"multiplicadores_mes": {"12": 1.35}})


def test_arredondamento_e_aceito():
    v = VerificadorProveniencia()
    saidas = [{"resultado": {"valor": 1422.38}}]
    for texto in ["1.422,38", "1.422,4", "1.422"]:
        assert v.verificar(texto, saidas).ok, texto


def test_arredondamento_grosseiro_e_barrado():
    v = VerificadorProveniencia()
    saidas = [{"resultado": {"valor": 1422.38}}]
    assert not v.verificar("cerca de 1.400", saidas).ok


def test_numero_inventado_e_barrado():
    v = VerificadorProveniencia()
    saidas = [{"resultado": {"valor": 1422.38}}]
    ver = v.verificar("As vendas foram 1.422,38, alta de 41,3%.", saidas)
    assert not ver.ok
    assert [o.texto for o in ver.orfaos] == ["41,3"]


def test_numero_do_enunciado_e_aceito():
    """Repetir o '15%' que o usuário escreveu é legítimo."""
    v = VerificadorProveniencia()
    ver = v.verificar("Com +15% de fluxo…", [{"resultado": {}}],
                      pergunta="e se o fluxo subir 15%?")
    assert ver.ok


def test_nao_converte_proporcao_em_percentual():
    """0.93 no payload não autoriza '93%' no texto: isso seria aritmética do modelo."""
    v = VerificadorProveniencia()
    assert not v.verificar("93%", [{"resultado": {"elasticidade": 0.93}}]).ok


def test_resposta_sem_numeros_passa():
    assert VerificadorProveniencia().verificar("Não tenho esse dado.", []).ok
