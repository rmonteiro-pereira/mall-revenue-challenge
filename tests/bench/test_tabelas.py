"""Testes da matriz de confusão da escolha de ferramenta.

O que estes testes protegem não é a aritmética — é a HONESTIDADE da tabela. A
matriz existe para dizer para onde foi a decisão errada, e as três formas de ela
mentir são: contar pertinência achando que conta escolha, apagar os casos que não
deviam chamar ferramenta nenhuma, e engolir um nome de ferramenta inventado numa
das cinco colunas legítimas. Um teste para cada.
"""

from __future__ import annotations

from src.bench.tabelas import (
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


# -------------------------------------------------------------------------- #
# defesa de proveniencia das tabelas (ex-test_agent_defesa_proveniencia.py)
# -------------------------------------------------------------------------- #
# Testes da tabela que mede a defesa de proveniência.
# 
# Esta é a única tabela do benchmark cuja função é poder DESMENTIR o projeto. A
# afirmação central — "nenhum número sem origem verificável chega ao usuário" — só
# vale publicada se a tabela que a sustenta também souber contradizê-la. Então o que
# estes testes protegem não é o caminho feliz: é o caminho em que a defesa falha.

from src.bench.tabelas import _em_gpu, tabela_defesa_proveniencia
def execucao_defesa(orfaos: list[str], degradada: bool, intervencoes: int = 0,
             descartes: int = 0) -> dict:
    return {"id": "f01", "orfaos": orfaos, "resposta_degradada": degradada,
            "intervencoes_guardrail": intervencoes, "descarte_silencioso": descartes}


def relatorio(execucoes: list[dict]) -> dict:
    return {"modelos": [{"modelo": "m", "modos": {"nativo": {"execucoes": execucoes}}}]}


def test_orfao_barrado_nao_conta_como_publicado():
    """Órfão encontrado e resposta degradada é a defesa FUNCIONANDO, não falhando."""
    saida = tabela_defesa_proveniencia(relatorio([execucao_defesa(["-20"], degradada=True)]))
    assert "Nenhum número sem procedência chegou" in saida


def test_orfao_em_resposta_entregue_derruba_a_afirmacao():
    """Se um órfão sobrevive numa resposta NÃO degradada, a tabela tem de dizer.

    Este é o teste que dá valor a todos os outros. Sem ele, a tabela seria um
    carimbo: mediria só o caso em que o projeto está certo.
    """
    saida = tabela_defesa_proveniencia(relatorio([execucao_defesa(["+5"], degradada=False)]))
    assert "1 execução(ões) entregaram resposta com número sem procedência" in saida
    assert "a afirmação do projeto não se sustenta" in saida


def test_conta_orfaos_e_execucoes_separadamente():
    """Uma execução pode carregar vários órfãos; as duas contagens não se confundem."""
    saida = tabela_defesa_proveniencia(relatorio([
        execucao_defesa(["-20", "+5", "1"], degradada=True),
        execucao_defesa([], degradada=False),
    ]))
    linha = [l for l in saida.splitlines() if l.startswith("| `m`")][0]
    celulas = [c.strip() for c in linha.split("|")]
    # modelo, base, modo, execuções, intervenções, órfãos, execuções com órfão, ...
    assert celulas[4] == "2", "duas execuções no total"
    assert celulas[6] == "3", "três órfãos"
    assert celulas[7] == "1", "numa única execução"


def test_execucao_sem_orfao_nao_inventa_falha():
    saida = tabela_defesa_proveniencia(relatorio([execucao_defesa([], degradada=False)]))
    assert "Nenhum número sem procedência chegou" in saida


def test_modelo_sem_execucao_nao_vira_linha():
    vazio = {"modelos": [{"modelo": "m", "modos": {"nativo": {"execucoes": []}}}]}
    assert tabela_defesa_proveniencia(vazio) == "_Sem execuções._"


def test_em_gpu_admite_quando_ninguem_mediu():
    """A célula vazia era `—`, e `—` o leitor lê como "não se aplica".

    A diferença importa porque a consulta que preenche esse campo volta vazia
    justamente quando o modelo NÃO está residente — o silêncio era o sintoma
    disfarçado de "tudo bem".
    """
    assert _em_gpu({}) == "não medido"
    assert _em_gpu({"residente": [], "carga": {}}) == "não medido"


def test_em_gpu_prefere_o_campo_explicito_da_carga():
    m = {"carga": {"fracao_em_vram": 0.95},
         "residente": [{"vram_gb": 20.0, "total_gb": 20.0}]}
    assert _em_gpu(m) == "95%"


def test_em_gpu_cai_para_residente_nas_baterias_antigas():
    """Corridas anteriores ao campo `fracao_em_vram` continuam legíveis."""
    assert _em_gpu({"residente": [{"vram_gb": 5.48, "total_gb": 5.48}]}) == "100%"


def test_modelo_em_andamento_nao_derruba_a_tabela():
    rel = {"modelos": [{"modelo": "rodando", "modos": None},
                       {"modelo": "m", "modos": {"nativo": {
                           "execucoes": [execucao_defesa([], degradada=False)]}}}]}
    saida = tabela_defesa_proveniencia(rel)
    assert "`m`" in saida and "rodando" not in saida
