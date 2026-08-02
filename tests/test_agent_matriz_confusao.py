"""Testes da matriz de confusão da escolha de ferramenta.

O que estes testes protegem não é a aritmética — é a HONESTIDADE da tabela. A
matriz existe para dizer para onde foi a decisão errada, e as três formas de ela
mentir são: contar pertinência achando que conta escolha, apagar os casos que não
deviam chamar ferramenta nenhuma, e engolir um nome de ferramenta inventado numa
das cinco colunas legítimas. Um teste para cada.
"""

from __future__ import annotations

from src.agent.matriz_confusao import (
    COLUNAS,
    INEXISTENTE,
    LINHAS,
    NENHUMA,
    de_relatorio,
    matriz,
)


def execucao(esperada: str | None, usadas: list[str]) -> dict:
    return {"ferramenta_esperada": esperada, "ferramentas_usadas": usadas}


def test_a_diagonal_conta_o_acerto():
    m = matriz([execucao("query_data", ["query_data"])])
    assert m["contagem"]["query_data"]["query_data"] == 1
    assert m["pertinencia_vs_primeira"]["primeira_escolha_pct"] == 100.0


def test_primeira_escolha_nao_perdoa_o_que_pertinencia_perdoa():
    """`bench.py:245` marca acerto se a certa está ENTRE as chamadas.

    Um modelo que chuta `get_model_card`, não gosta da resposta e só então chama
    `query_data` acertou o alvo por tentativa e erro. Isso pode ser sucesso do
    agente; não é escolha de ferramenta. A matriz registra a decisão inicial, e o
    rodapé publica as duas leituras para que a diferença fique visível em vez de
    ser escolhida em silêncio.
    """
    m = matriz([execucao("query_data", ["get_model_card", "query_data"])])
    assert m["contagem"]["query_data"]["get_model_card"] == 1
    assert m["contagem"]["query_data"]["query_data"] == 0
    p = m["pertinencia_vs_primeira"]
    assert p["pertinencia_pct"] == 100.0
    assert p["primeira_escolha_pct"] == 0.0


def test_caso_sem_ferramenta_esperada_vira_linha_propria():
    """Onze dos 42 casos exigem NÃO agir — recusar ou explicar.

    Se essas execuções não tivessem linha, a competência mais difícil da suíte
    sumiria da tabela, e o denominador de `tool selection` continuaria a ignorá-las
    sem que ninguém percebesse.
    """
    m = matriz([execucao(None, []), execucao(None, ["get_model_card"])])
    assert m["contagem"][NENHUMA][NENHUMA] == 1
    assert m["contagem"][NENHUMA]["get_model_card"] == 1
    # Não entram na taxa, exatamente como em bench.py:360.
    assert m["pertinencia_vs_primeira"]["n"] == 0
    assert m["pertinencia_vs_primeira"]["pertinencia_pct"] is None


def test_nome_inventado_nao_se_disfarca_de_ferramenta_legitima():
    """`qwen3-coder:30b` chamou `scenario` em modo nativo, que não existe.

    Se o nome caísse em `scenario_impact` por parecido, a tabela diria que o
    modelo escolheu uma ferramenta válida — e a assimetria que mais interessa
    (com gramática, inventar nome é impossível por construção) desapareceria.
    """
    m = matriz([execucao("scenario_impact", ["scenario"])])
    assert m["contagem"]["scenario_impact"][INEXISTENTE] == 1
    assert m["contagem"]["scenario_impact"]["scenario_impact"] == 0
    assert m["nomes_inventados"] == 1


def test_toda_execucao_cai_em_exatamente_uma_celula():
    execucoes = [
        execucao("query_data", ["query_data"]),
        execucao("query_data", ["get_model_card", "query_data"]),
        execucao("forecast_sales", []),
        execucao(None, ["scenario"]),
        execucao("event_effect", ["event_effect", "query_data"]),
    ]
    m = matriz(execucoes)
    total = sum(m["contagem"][l][c] for l in LINHAS for c in COLUNAS)
    assert total == len(execucoes)


def test_multi_ferramenta_conta_execucoes_e_nao_chamadas():
    m = matriz([execucao("query_data", ["query_data", "get_model_card", "event_effect"]),
                execucao("query_data", ["query_data"])])
    assert m["multi_ferramenta"] == 1


def test_modelo_em_andamento_nao_entra_no_relatorio():
    """Um modelo ainda rodando tem `modos: None`, e a matriz não pode inventá-lo."""
    relatorio = {
        "bases": [{"base": "real"}],
        "modelos": [
            {"modelo": "pronto", "modos": {
                "nativo": {"execucoes": [execucao("query_data", ["query_data"])]}}},
            {"modelo": "rodando", "modos": None, "em_andamento": True},
        ],
    }
    saida = de_relatorio(relatorio)
    assert list(saida["por_modelo"]) == ["pronto @ real"]
    assert saida["bases"] == ["real"]


def test_duas_bases_do_mesmo_modelo_nao_se_sobrescrevem():
    """O rótulo carrega a base porque sem ela uma corrida sumia em silêncio.

    `por_modelo[modelo][modo] = ...` sobrescreve: medido o mesmo modelo na base real
    e na sintética, a segunda apagava a primeira e a matriz saía com metade das
    execuções sem que nada acusasse. Perda silenciosa é o modo de falha que este
    projeto trata como o pior.
    """
    relatorio = {
        "bases": [{"base": "real"}, {"base": "sintetico"}],
        "modelos": [
            {"modelo": "m", "base": "real", "modos": {"nativo": {"execucoes": [
                execucao("query_data", ["query_data"])]}}},
            {"modelo": "m", "base": "sintetico", "modos": {"nativo": {"execucoes": [
                execucao("query_data", ["get_model_card"])]}}},
        ],
    }
    saida = de_relatorio(relatorio)
    assert sorted(saida["por_modelo"]) == ["m @ real", "m @ sintetico"]
    # E o agregado também separa: somar as duas juntaria decisões sobre dados
    # diferentes numa célula só.
    assert sorted(saida["por_modo"]) == ["nativo @ real", "nativo @ sintetico"]
    real = saida["por_modelo"]["m @ real"]["nativo"]["contagem"]
    sint = saida["por_modelo"]["m @ sintetico"]["nativo"]["contagem"]
    assert real["query_data"]["query_data"] == 1
    assert sint["query_data"]["get_model_card"] == 1


def test_modo_sem_execucao_nao_vira_matriz_vazia():
    """Modo gravado mas sem execuções é ausência de dado, não uma matriz de zeros."""
    relatorio = {"modelos": [{"modelo": "m", "modos": {"gramatica": {"execucoes": []}}}]}
    saida = de_relatorio(relatorio)
    assert saida["por_modelo"] == {}
    assert saida["por_modo"] == {}
