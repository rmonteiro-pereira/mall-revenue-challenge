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


@pytest.mark.parametrize("mes,esperado", [
    (13, 1),         # "janeiro do ano que vem" — o llama3.1 manda isto
    (24, 12),
    (12, 12),
    ("13", 1),
])
def test_projecao_aceita_mes_alem_de_dezembro(repo, mes, esperado):
    """Regressão: `mes=13` recusado matava a pergunta de projeção da demo.

    Depois que `mes=1..12` passou a significar "a próxima ocorrência", 13..24 virou
    a mesma coisa escrita por índice absoluto — e por isso `anos_a_frente` é 1 nos
    dois casos. Aceitar as duas grafias é o que faz a pergunta sobreviver ao modelo
    que a escreve de um jeito ou de outro.
    """
    r = tools.executar(repo, "forecast_sales", {"mes": mes})
    assert "erro" not in r, r.get("erro")
    assert r["resultado"]["projecoes"][0]["mes_num"] == esperado
    assert r["resultado"]["anos_a_frente"] == 1


def test_mes_1_e_mes_13_sao_o_mesmo_ponto_no_futuro(repo):
    """As duas grafias de "janeiro do ano que vem" têm que devolver o mesmo ponto.

    É o caso `f02` da suíte, que aceita `mes` em (1, 13). Antes as duas grafias
    devolviam coisas DIFERENTES — 1 era o janeiro observado (ajuste) e 13 era o
    janeiro seguinte (previsão) — e o caso passava com qualquer uma das duas, ou
    seja, aceitava a resposta errada como certa.
    """
    um = tools.executar(repo, "forecast_sales", {"mes": 1})["resultado"]["projecoes"][0]
    treze = tools.executar(repo, "forecast_sales", {"mes": 13})["resultado"]["projecoes"][0]
    assert um == treze
    assert um["periodo"] == "Janeiro (ano+1)"


def test_projecao_avisa_que_nao_ha_tendencia(repo):
    """O modelo repete o patamar do ano observado, e isso é dito em toda projeção.

    Antes esta premissa só aparecia quando `mes>12`, como se projetar "janeiro"
    fosse menos extrapolação do que projetar "mês 13". Agora todo ponto é futuro,
    então a premissa vale sempre — e ela é a que sustenta o número.
    """
    for args in ({"mes": 13}, {"mes": 1}, {"horizonte": 3}, {}):
        premissas = tools.executar(repo, "forecast_sales", args)["resultado"]["premissas"]
        assert any("sem tendência de crescimento" in p for p in premissas), args


def test_projecao_mes_absurdo_ainda_recusa(repo):
    assert "erro" in tools.executar(repo, "forecast_sales", {"mes": 999})


@pytest.mark.parametrize("mes", [0, -1, -12, 25, 999])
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

    O 25 entrou com a faixa nova: a ferramenta vai até 24 (um ano à frente, nas duas
    grafias) e recusa além disso de propósito — sem termo de tendência, o segundo ano
    devolveria o número idêntico ao do primeiro, e entregá-lo seria vender distância
    como conteúdo.
    """
    assert "erro" in tools.executar(repo, "forecast_sales", {"mes": mes})


def test_a_faixa_de_mes_do_esquema_e_a_faixa_que_a_ferramenta_aceita(repo):
    """O esquema JSON tem que permitir exatamente o que a ferramenta aceita.

    Este é o defeito 3 em forma de teste. O esquema declarava `maximum: 12` enquanto
    a ferramenta aceitava até 120 — e como no modo gramática a decodificação é
    restringida pelo esquema, o único caminho para o futuro (`mes>12`) existia no
    código e era INALCANÇÁVEL pelo agente. Divergência entre os dois não é detalhe de
    documentação: é funcionalidade morta que ninguém vê morrer.
    """
    esquema = next(f for f in tools.ESPECIFICACOES if f["name"] == "forecast_sales")
    faixa = esquema["parameters"]["properties"]["mes"]
    assert (faixa["minimum"], faixa["maximum"]) == (1, tools.MAX_MES_FUTURO)
    # o limite é aceito; o primeiro valor além dele é recusado
    assert "erro" not in tools.executar(repo, "forecast_sales", {"mes": faixa["maximum"]})
    assert "erro" in tools.executar(repo, "forecast_sales", {"mes": faixa["maximum"] + 1})
    assert "erro" in tools.executar(repo, "forecast_sales", {"mes": faixa["minimum"] - 1})


def test_projecao_de_horizonte_12_cobre_o_ANO_SEGUINTE(repo):
    """Doze passos à frente são os doze meses DEPOIS de dezembro, não o ano observado.

    Este teste fixava o defeito: ele exigia `[1..12]` como `mes_num` e nada mais, o
    que era satisfeito pelo comportamento errado — `horizonte=12` devolvia os doze
    meses do ano que JÁ aconteceu, e o dono do projeto leu isso como projeção. Os
    números de janeiro a dezembro voltam a aparecer, mas agora cada um vem com o
    passo, o ano e o rótulo que dizem em que tempo ele está.
    """
    r = tools.executar(repo, "forecast_sales", {"horizonte": 12})["resultado"]
    projs = r["projecoes"]
    assert [p["passos_a_frente"] for p in projs] == list(range(1, 13))
    assert [p["mes_num"] for p in projs] == list(range(1, 13))
    assert all(p["anos_a_frente"] == 1 for p in projs)
    assert projs[0]["periodo"] == "Janeiro (ano+1)"
    assert projs[-1]["periodo"] == "Dezembro (ano+1)"
    assert r["ultimo_mes_observado"] == {"mes_num": 12, "mes_nome": "Dezembro"}


def test_todo_ponto_projetado_e_posterior_ao_ultimo_mes_observado(repo):
    """O invariante do entregável, conferido em toda forma de chamar a ferramenta."""
    chamadas = [{}, {"horizonte": 1}, {"horizonte": 12}, {"mes": 1}, {"mes": 12},
                {"mes": 13}, {"mes": "dezembro"}, {"loja": "Moda Viva", "horizonte": 6}]
    for args in chamadas:
        r = tools.executar(repo, "forecast_sales", args)["resultado"]
        assert r["ultimo_mes_observado"]["mes_num"] == 12, args
        for p in r["projecoes"]:
            assert p["passos_a_frente"] >= 1, (args, p)
            assert p["anos_a_frente"] >= 1, (args, p)
            assert p["periodo"].endswith(f"(ano+{p['anos_a_frente']})"), (args, p)


def test_ajuste_no_ano_observado_viaja_separado_e_com_outro_nome(repo):
    """O ajuste dentro da amostra não se perdeu — mudou de nome e de bloco.

    O valor ajustado é legítimo e é usado (a página 3 do Power BI compara observado ×
    modelo). O que não podia continuar era a MESMA palavra cobrir previsão e ajuste.
    Aqui os dois convivem no payload com nomes distintos, e o teste fixa a identidade
    numérica entre eles: ela não é bug, é o modelo sem termo de tendência dizendo em
    voz alta que o ano seguinte é o patamar do ano observado.
    """
    r = tools.executar(repo, "forecast_sales", {"mes": 12})["resultado"]
    p = r["projecoes"][0]
    ajuste = p["ajuste_no_ano_observado"]
    assert ajuste["vendas_m2_ajustada"] == p["vendas_m2_projetada"]
    observado = repo.fato[repo.fato["mes_num"] == 12]["vendas_m2"].mean()
    assert ajuste["vendas_m2_observado"] == pytest.approx(observado, abs=0.01)
    assert "ajuste" in r["ajuste_vs_previsao"].lower()
    assert "previsão" in r["ajuste_vs_previsao"].lower()


def test_horizonte_longo_degrada_em_voz_alta(repo):
    """Doze meses à frente é uma afirmação mais forte do que um mês, e tem que soar assim.

    Não dá para alargar o intervalo com honestidade — não há de onde tirar a variância
    extra, e inventá-la seria pior do que não ter. O que degrada, então, é a afirmação:
    o ponto distante sai, anunciado como cenário de patamar.
    """
    curto = tools.executar(repo, "forecast_sales", {"horizonte": 1})
    longo = tools.executar(repo, "forecast_sales", {"horizonte": 12})
    assert curto["resultado"]["alcance_longo"] is False
    assert longo["resultado"]["alcance_longo"] is True
    assert not any("ALCANCE LONGO" in x for x in curto["ressalvas"])
    assert any("ALCANCE LONGO" in x for x in longo["ressalvas"])
    # E o aviso é para o LEITOR: não pode ser classificado como instrução, que é a única
    # classe que some da tela.
    assert not any("ALCANCE LONGO" in x for x in longo["ressalvas_de_instrucao"])


def test_o_rotulo_de_ano_nao_vira_orfao_no_verificador(repo):
    """O rótulo "(ano+1)" tem um algarismo dentro, e o guardrail confere todo algarismo.

    O verificador é de grafia, não de valor: um rótulo novo com número é uma chance
    nova de reprovar uma resposta CORRETA. Se o payload não sustentasse o "1" de
    "ano+1", a ferramenta estaria mandando o modelo escrever algo que ela mesma faz
    o guardrail barrar — o defeito medido em `event_effect` com o percentual.
    """
    from src.agent.guardrail import VerificadorProveniencia

    for args in ({"mes": 1}, {"mes": 13}, {"horizonte": 12}, {"loja": "Moda Viva"}):
        saida = tools.executar(repo, "forecast_sales", args)
        p = saida["resultado"]["projecoes"][0]
        frase = (f"A projeção para {p['periodo']} é de "
                 f"{p['vendas_m2_projetada']:.2f}".replace(".", ",")
                 + f" por m², {p['passos_a_frente']} mês(es) depois do último mês observado.")
        assert VerificadorProveniencia().verificar(frase, [saida]).ok, frase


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
