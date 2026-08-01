"""Testes das cinco ferramentas: contrato de saída, recusas e ressalvas embutidas.

Rodam contra as fixtures da CH-3 (`forcar_fixture=True`) para não depender de a CH-1 e
a CH-2 terem entregue, e para não tocar em dado do empregador.
"""

from __future__ import annotations

import pytest

from src.agent import tools
from src.agent.loader import Repositorio


@pytest.fixture(scope="module")
def repo() -> Repositorio:
    r = Repositorio(forcar_fixture=True)
    r.fato
    return r


# --------------------------------------------------------------------------- #
def test_envelope_padrao(repo):
    for nome in tools.FERRAMENTAS:
        args = {"metrica": "vendas_m2", "agregacao": "media"} if nome == "query_data" else {}
        if nome == "scenario_impact":
            args = {"variacao_fluxo_pct": 10}
        if nome == "event_effect":
            args = {"mes": 12}
        saida = tools.executar(repo, nome, args)
        assert saida["ferramenta"] == nome
        assert "ressalvas" in saida and isinstance(saida["ressalvas"], list)
        assert "fonte" in saida
        assert ("resultado" in saida) ^ ("erro" in saida)


def test_ferramenta_inexistente_nao_explode(repo):
    assert "erro" in tools.executar(repo, "run_sql", {"q": "select 1"})


def test_argumento_invalido_nao_explode(repo):
    assert "erro" in tools.executar(repo, "query_data", {"metrica": "lucro",
                                                        "agregacao": "media"})
    assert "erro" in tools.executar(repo, "event_effect", {"mes": 13})


# --------------------------------------------------------------------------- #
# query_data
# --------------------------------------------------------------------------- #
def test_ranking_ordenado(repo):
    r = tools.executar(repo, "query_data", {"metrica": "vendas_m2", "agregacao": "ranking"})
    itens = r["resultado"]["ranking"]
    assert len(itens) == 10
    valores = [i["vendas_m2"] for i in itens]
    assert valores == sorted(valores, reverse=True)
    assert [i["posicao"] for i in itens] == list(range(1, 11))


def test_maximo_informa_onde(repo):
    r = tools.executar(repo, "query_data",
                       {"metrica": "vendas_m2", "agregacao": "maximo", "mes": 12})
    assert r["resultado"]["onde"]["mes_num"] == 12
    assert r["resultado"]["onde"]["evento"]


def test_recusa_somar_fluxo_entre_lojas(repo):
    """A armadilha do 'fluxo total do shopping'."""
    r = tools.executar(repo, "query_data", {"metrica": "fluxo_mil", "agregacao": "soma"})
    assert "erro" in r
    # Igualdade, não substring. A §6.1 do relatório afirma que o agente "devolve isto,
    # literalmente" e cita a frase inteira; o README a copia. Quem embrulhasse o erro
    # (`erro=f"Recusado: {_SEM_SOMA[m]}"`) mantinha o teste de substring verde e as duas
    # afirmações falsas, caladas.
    assert r["erro"] == tools._SEM_SOMA["fluxo_mil"]


def test_recusa_somar_vendas_por_m2_entre_lojas(repo):
    """Sem GLA, somar R$/m² de 10 lojas não vira receita."""
    r = tools.executar(repo, "query_data", {"metrica": "vendas_m2", "agregacao": "soma"})
    assert "erro" in r
    assert r["erro"] == tools._SEM_SOMA["vendas_m2"]


def test_soma_dentro_de_uma_loja_e_permitida_com_ressalva(repo):
    r = tools.executar(repo, "query_data",
                       {"metrica": "vendas_m2", "agregacao": "soma", "loja": "Moda Viva"})
    assert "resultado" in r
    assert any("não receita" in x or "acumulado" in x for x in r["ressalvas"])


def test_filtro_por_mes_traz_ressalva_de_confundimento(repo):
    r = tools.executar(repo, "query_data",
                       {"metrica": "vendas_m2", "agregacao": "media", "mes": 12})
    assert any("inseparáveis" in x for x in r["ressalvas"])


def test_loja_ambigua_ou_inexistente(repo):
    assert "erro" in tools.executar(repo, "query_data",
                                    {"metrica": "vendas_m2", "agregacao": "media",
                                     "loja": "Loja Que Não Existe"})


def test_nome_parcial_de_loja_resolve(repo):
    r = tools.executar(repo, "query_data",
                       {"metrica": "vendas_m2", "agregacao": "media", "loja": "moda viva"})
    assert r["argumentos"]["loja"] == "Moda Viva"


# --------------------------------------------------------------------------- #
# forecast_sales
# --------------------------------------------------------------------------- #
def test_projecao_traz_premissas_nao_vazias(repo):
    r = tools.executar(repo, "forecast_sales", {"mes": 1})
    premissas = r["resultado"]["premissas"]
    assert len(premissas) >= 5
    texto = " ".join(premissas).lower()
    assert "extrapolação" in texto
    assert "holdout" in texto or "fora da amostra" in texto


def test_projecao_intervalo_contem_o_ponto(repo):
    p = tools.executar(repo, "forecast_sales", {"mes": 12})["resultado"]["projecoes"][0]
    lo, hi = p["intervalo_95"]
    assert lo <= p["vendas_m2_projetada"] <= hi


@pytest.mark.parametrize("mes,esperado,anos", [
    (13, 1, 1),      # "janeiro do ano que vem" — o llama3.1 manda isto
    (24, 12, 1),
    (25, 1, 2),
    (12, 12, 0),
    ("13", 1, 1),
])
def test_projecao_aceita_mes_alem_de_dezembro(repo, mes, esperado, anos):
    """Regressão: `mes=13` recusado matava a pergunta de projeção da demo."""
    r = tools.executar(repo, "forecast_sales", {"mes": mes})
    assert "erro" not in r, r.get("erro")
    assert r["resultado"]["projecoes"][0]["mes_num"] == esperado
    assert r["resultado"]["anos_a_frente"] == anos


def test_projecao_alem_de_dezembro_avisa_que_e_o_mesmo_padrao(repo):
    r = tools.executar(repo, "forecast_sales", {"mes": 13})
    assert any("sem tendência de crescimento" in p for p in r["resultado"]["premissas"])


def test_projecao_mes_absurdo_ainda_recusa(repo):
    assert "erro" in tools.executar(repo, "forecast_sales", {"mes": 999})


@pytest.mark.parametrize("mes", [0, -1, -12, 999])
def test_forecast_recusa_mes_fora_da_faixa(repo, mes):
    """A guarda da ferramenta contra mês inválido, conferida sem passar pelo LLM.

    Ela era coberta de lado, pelo caso x03 da suíte, que mandava o modelo emitir
    `mes=0` e esperava o erro. Só que o esquema de `forecast_sales` declara
    `minimum: 1`, e no modo gramática a decodificação é restringida por ele — o
    `0` não é emitível, o modelo mandava `mes=1`, e o caso reprovava nas 6
    execuções. A expectativa era insatisfazível por construção.

    x03 passou a medir a redação da resposta; a guarda da ferramenta é conferida
    aqui, direto, que é onde ela sempre deveria ter sido conferida — sem GPU, sem
    variância de modelo, e sem depender de o modelo violar o próprio esquema para
    o teste ter chance de rodar.
    """
    assert "erro" in tools.executar(repo, "forecast_sales", {"mes": mes})


def test_projecao_de_horizonte_12_cobre_o_ano(repo):
    projs = tools.executar(repo, "forecast_sales", {"horizonte": 12})["resultado"]["projecoes"]
    assert [p["mes_num"] for p in projs] == list(range(1, 13))


def test_projecao_por_loja_reproduz_o_patamar_da_loja(repo):
    """A média geométrica das 12 projeções tem que bater com a da loja observada."""
    import numpy as np

    projs = tools.executar(repo, "forecast_sales",
                           {"loja": "Moda Viva", "horizonte": 12})["resultado"]["projecoes"]
    proj = np.exp(np.mean(np.log([p["vendas_m2_projetada"] for p in projs])))
    obs = repo.fato[repo.fato["loja"] == "Moda Viva"]["vendas_m2"]
    assert proj == pytest.approx(np.exp(np.mean(np.log(obs))), rel=0.01)


# --------------------------------------------------------------------------- #
# scenario_impact
# --------------------------------------------------------------------------- #
def test_cenario_elasticidade_menor_que_um_amortece(repo):
    r = tools.executar(repo, "scenario_impact", {"variacao_fluxo_pct": 15})["resultado"]
    assert 0 < r["variacao_vendas_pct"] < 15   # elasticidade < 1
    assert r["elasticidade_usada"] < 1.0


def test_cenario_negativo(repo):
    r = tools.executar(repo, "scenario_impact", {"variacao_fluxo_pct": -20})["resultado"]
    assert r["variacao_vendas_pct"] < 0


def test_cenario_recusa_queda_impossivel(repo):
    assert "erro" in tools.executar(repo, "scenario_impact", {"variacao_fluxo_pct": -150})


def test_cenario_avisa_extrapolacao(repo):
    r = tools.executar(repo, "scenario_impact", {"variacao_fluxo_pct": 300})
    assert any("EXTRAPOLAÇÃO" in x for x in r["ressalvas"])


def test_cenario_diz_que_nao_e_causal(repo):
    r = tools.executar(repo, "scenario_impact", {"variacao_fluxo_pct": 15})
    assert any("não é o efeito causal" in x.lower() or "associação" in x.lower()
               for x in r["ressalvas"])


# --------------------------------------------------------------------------- #
# event_effect
# --------------------------------------------------------------------------- #
def test_evento_sempre_traz_confundimento(repo):
    """A ressalva de colinearidade mês/evento vem em TODOS os meses."""
    for mes in range(1, 13):
        r = tools.executar(repo, "event_effect", {"mes": mes})
        junta = " ".join(r["ressalvas"]).lower()
        assert "colineares" in junta
        assert "12 eventos para 12 meses" in junta


def test_evento_aceita_nome_do_mes(repo):
    r = tools.executar(repo, "event_effect", {"mes": "dezembro"})
    assert r["resultado"]["mes_num"] == 12


def test_vendas_por_visitante_vem_tambem_em_percentual(repo):
    """A redação correta em porcentagem não pode virar órfã do verificador.

    Regressão de um defeito medido, não hipotético: com só o índice (0.9482) no
    payload, o modelo escrevia "ficam em 94,82% da média anual" — a mesma
    afirmação, na unidade que um humano lê — e o verificador de proveniência
    reprovava, porque ele confere grafia e não valor. Foram 2 refações em 15
    execuções da avaliação-vitrine, num turno CORRETO.

    O conserto é aqui e não no verificador: `test_nao_converte_proporcao_em_percentual`
    continua valendo, porque uma elasticidade de 0.93 escrita como "93%" é abuso
    de unidade e nenhuma regex distingue a razão do coeficiente. A ferramenta sabe
    o que está emitindo; o verificador não.
    """
    from src.agent.guardrail import VerificadorProveniencia

    for mes in range(1, 13):
        saida = tools.executar(repo, "event_effect", {"mes": mes})
        obs = saida["resultado"]["observado"]
        indice = obs["indice_vendas_por_visitante"]
        nivel = obs["vendas_por_visitante_pct_da_media_anual"]
        variacao = obs["variacao_vendas_por_visitante_pct_vs_media_anual"]
        assert nivel == pytest.approx(100.0 * indice, abs=0.011)
        assert variacao == pytest.approx(nivel - 100.0, abs=0.011)

        # A frase reprovada ao vivo, reconstruída mês a mês, tem que passar.
        frase = (f"As vendas por visitante ficam em {nivel:.2f}".replace(".", ",")
                 + "% da média anual.")
        assert VerificadorProveniencia().verificar(frase, [saida]).ok, frase


def test_dezembro_e_pico_marco_e_vale(repo):
    dez = tools.executar(repo, "event_effect", {"mes": 12})["resultado"]
    mar = tools.executar(repo, "event_effect", {"mes": 3})["resultado"]
    assert dez["multiplicador_mes"] > 1.0 > mar["multiplicador_mes"]
    assert mar["evento"].lower().startswith("sem evento")


# --------------------------------------------------------------------------- #
# get_model_card
# --------------------------------------------------------------------------- #
def test_model_card_lista_o_que_nao_pode(repo):
    r = tools.executar(repo, "get_model_card", {})["resultado"]
    assert r["nao_pode_afirmar"]
    claims = " ".join(x["claim"] for x in r["nao_pode_afirmar"]).lower()
    assert "natal" in claims


def test_model_card_expoe_a_forma_da_base(repo):
    """As recusas citam '120 observações'; o número precisa ter proveniência."""
    r = tools.executar(repo, "get_model_card", {})["resultado"]
    assert r["n_observacoes"] == 120
    assert r["n_lojas"] == 10 and r["n_meses"] == 12


# --------------------------------------------------------------------------- #
# A gramática restringe a decisão; a FAIXA é problema da ferramenta.
# CONTRATO-ISSUES #26.
# --------------------------------------------------------------------------- #

def test_cenario_absurdo_e_recusado_em_vez_de_entregue_com_ressalva(repo):
    """`variacao de fluxo 100000` produzia `variacao_vendas_pct=46585.95` e entregava,
    com uma ressalva de extrapolação anexada — como se ressalva consertasse número que
    não se sustenta. GBNF não expressa `minimum`/`maximum`, então o conserto é aqui."""
    s = tools.executar(repo, "scenario_impact",
                       {"mes": 3, "variacao_fluxo_pct": 100000})
    assert s["erro"], "cenário absurdo tem de ser recusado"
    assert s.get("resultado") is None
    # O erro nomeia os dois números para o modelo poder se corrigir sozinho.
    assert "100000" in s["erro"] and "%" in s["erro"]


def test_cenario_ambicioso_mas_plausivel_continua_passando(repo):
    """O contrapositivo. Recusar tudo seria tão errado quanto aceitar tudo — e sem este
    teste o limite poderia ser apertado até matar a pergunta 3 da demo."""
    for v in (15, 50, 100):
        s = tools.executar(repo, "scenario_impact",
                           {"mes": 3, "variacao_fluxo_pct": v})
        assert not s.get("erro"), (v, s.get("erro"))
        assert s["resultado"]["variacao_vendas_pct"] is not None


def test_extrapolacao_dentro_do_limite_sai_com_ressalva(repo):
    """Entre a faixa observada e o limite, o número sai — mas anunciado."""
    s = tools.executar(repo, "scenario_impact",
                       {"mes": 3, "variacao_fluxo_pct": 300})
    assert not s.get("erro")
    assert any("EXTRAPOLA" in r.upper() for r in s["ressalvas"])


@pytest.mark.parametrize("v", [float("inf"), float("-inf"), float("nan")])
def test_valor_nao_finito_e_recusado(repo, v):
    """`inf` atravessava e virava `Infinity` no JSON do payload, que não é JSON válido."""
    s = tools.executar(repo, "scenario_impact", {"mes": 3, "variacao_fluxo_pct": v})
    assert s["erro"] and "finito" in s["erro"]


def test_argumentos_da_gramatica_nao_aceitam_chave_extra():
    """O envelope da decisão sempre teve `additionalProperties: False`, mas `argumentos`
    entrava cru — a gramática restringia QUAL ferramenta e não o que ia dentro dela."""
    from src.agent.llm import esquema_de_decisao

    esquema = esquema_de_decisao(tools.ESPECIFICACOES)
    ramos = [r for r in esquema["oneOf"] if "ferramenta" in r["properties"]]
    assert ramos
    for ramo in ramos:
        assert ramo["properties"]["argumentos"]["additionalProperties"] is False, \
            ramo["properties"]["ferramenta"]["const"]


def test_fechar_argumentos_nao_muta_a_especificacao_compartilhada():
    """`ESPECIFICACOES` é o mesmo objeto do caminho nativo e do protocolo de decisão;
    mutar aqui vazaria para os dois."""
    from src.agent.llm import esquema_de_decisao

    esquema_de_decisao(tools.ESPECIFICACOES)
    assert all("additionalProperties" not in f["parameters"]
               for f in tools.ESPECIFICACOES)
