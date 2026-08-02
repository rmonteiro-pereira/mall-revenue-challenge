"""Testes do documento das 42 perguntas.

O risco deste gerador não é quebrar — é publicar com aparência de completo. As três
formas concretas: escolher o modelo de referência por preferência em vez de por
medição, apresentar um trecho de 600 caracteres como se fosse a resposta inteira, e
afirmar que nada foi cortado por orçamento de tokens sem conferir. Um teste para cada.
"""

from __future__ import annotations

from src.agent import suite
from src.agent.perguntas_doc import (
    _fechar_no_fim_de_frase,
    _nota_sobre_o_teto,
    montar,
    referencia,
)


def execucao(caso_id: str, sucesso: bool, resposta: str = "ok",
             repeticao: int = 1, saida_tokens: int = 100) -> dict:
    return {"id": caso_id, "categoria": "ferramenta", "repeticao": repeticao,
            "sucesso": sucesso, "resposta": resposta,
            "medidas": [{"saida_tokens": saida_tokens}]}


def relatorio(modelos: list[dict]) -> dict:
    return {"gerado_em": "2026-01-01T00:00:00+00:00",
            "protocolo": {"max_tokens": 1500}, "modelos": modelos}


def modelo(nome: str, base: str, modos: dict) -> dict:
    return {"modelo": nome, "base": base, "modos": modos}


def test_referencia_sai_do_numero_e_nao_de_preferencia():
    rel = relatorio([
        modelo("fraco", "real", {"nativo": {"execucoes": [
            execucao("f01", True), execucao("f02", False)]}}),
        modelo("forte", "real", {"nativo": {"execucoes": [
            execucao("f01", True), execucao("f02", True)]}}),
    ])
    assert referencia(rel) == ("forte", "nativo")


def test_referencia_ignora_a_base_sintetica():
    """O documento responde 'funciona no dado do cliente?'.

    Um modelo que vai melhor no substituto sintético não pode virar a referência da
    seção que apresenta a base real — seria escolher o palco em vez do resultado.
    """
    rel = relatorio([
        modelo("so_no_sintetico", "sintetico", {"nativo": {"execucoes": [
            execucao("f01", True), execucao("f02", True)]}}),
        modelo("no_real", "real", {"nativo": {"execucoes": [
            execucao("f01", True), execucao("f02", False)]}}),
    ])
    assert referencia(rel) == ("no_real", "nativo")


def test_referencia_e_none_quando_nada_concluiu():
    assert referencia(relatorio([{"modelo": "rodando", "modos": None}])) is None


def test_trecho_curto_nao_e_tocado():
    texto = "Resposta curta e completa."
    assert _fechar_no_fim_de_frase(texto) == texto


def test_trecho_no_limite_nao_quebra_palavra_e_marca_o_corte():
    texto = ("Primeira frase inteira. Segunda frase inteira. "
             + "x" * 560 + " palavraCortadaAoMei")
    saida = _fechar_no_fim_de_frase(texto)
    assert saida.endswith(" …")
    assert "palavraCortadaAoMei" not in saida


def test_nota_do_teto_avisa_quando_alguma_geracao_bateu():
    """A frase 'nada foi cortado por orçamento' tem de ser derivada, não escrita."""
    rel = relatorio([])
    limpo = [execucao("f01", True, saida_tokens=200)]
    estourado = [execucao("f01", True, saida_tokens=1500)]
    assert "nenhuma resposta" in _nota_sobre_o_teto(rel, limpo)
    assert "bateram no teto" in _nota_sobre_o_teto(rel, estourado)


def test_documento_traz_as_42_perguntas():
    execucoes = [execucao(c.id, True) for c in suite.CASOS]
    for e, caso in zip(execucoes, suite.CASOS):
        e["categoria"] = caso.categoria
    texto = montar(relatorio([modelo("m", "real", {"nativo": {"execucoes": execucoes}})]))
    assert len(suite.CASOS) == 42
    for caso in suite.CASOS:
        assert f"**{caso.id}**" in texto
        assert caso.pergunta in texto


def test_ausencia_da_base_sintetica_e_declarada_e_nao_omitida():
    execucoes = [execucao(c.id, True) for c in suite.CASOS]
    for e, caso in zip(execucoes, suite.CASOS):
        e["categoria"] = caso.categoria
    texto = montar(relatorio([modelo("m", "real", {"nativo": {"execucoes": execucoes}})]))
    assert "Só a base real foi medida" in texto


def test_modelo_em_andamento_nao_derruba_o_documento():
    rel = relatorio([{"modelo": "rodando", "modos": None, "em_andamento": True}])
    texto = montar(rel)
    assert "Nenhum modelo concluído" in texto
