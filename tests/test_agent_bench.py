"""Testes da suíte de benchmark e da sua instrumentação.

Nada aqui sobe modelo. O que se testa é o que decide se um número publicado está
certo: a comparação de argumentos, a detecção da chamada descartada, a validação
de esquema, os percentis — e, principalmente, a **coerência da própria suíte**
com o agente que ela mede.

`test_casos_com_erro_de_ferramenta_chegam_na_ferramenta` existe por um defeito
real: quatro casos foram escritos pedindo "a receita total do shopping" e "o
fluxo total do shopping", frases que o detector de escopo (`policy.py`)
intercepta antes de qualquer ferramenta ser chamada. O turno nunca chegava em
`query_data`, a expectativa nunca podia ser satisfeita, e o modelo levava a falha
por um erro do avaliador. Um caso mal escrito mede o avaliador, não o modelo.
"""

from __future__ import annotations

import pytest

from src.agent import suite, tools
from src.agent.bench import _percentil, _taxa, agregar
from src.agent.loader import Repositorio
from src.agent.medidas import (marca_de_chamada, validar_chamada,
                               validar_gramatica)
from src.agent.policy import detectar_recusa
from src.agent.suite import comparar_argumentos, em_portugues


@pytest.fixture(scope="module")
def repo() -> Repositorio:
    r = Repositorio(forcar_fixture=True)
    r.fato
    return r


# --------------------------------------------------------------------------- #
# a suíte
# --------------------------------------------------------------------------- #
def test_suite_tem_o_tamanho_e_a_cobertura_que_o_mandato_pede():
    # Teto subiu de 40 para 50 ao entrar a categoria `operacao`: seis perguntas escritas
    # do ponto de vista de quem OPERA o shopping, sem saber quais ferramentas existem.
    # O teto existe para a suíte não virar despejo, não para congelar a cobertura.
    assert 25 <= len(suite.CASOS) <= 50
    cobertas = {c.categoria for c in suite.CASOS}
    assert cobertas == set(suite.CATEGORIAS), f"faltam: {set(suite.CATEGORIAS) - cobertas}"


def test_ids_sao_unicos():
    ids = [c.id for c in suite.CASOS]
    assert len(ids) == len(set(ids))


def test_ferramentas_esperadas_existem():
    for caso in suite.CASOS:
        if caso.ferramenta is not None:
            assert caso.ferramenta in tools.FERRAMENTAS, caso.id


def test_casos_do_roteiro_original_continuam_na_suite():
    """`avaliar.CASOS` é a base de docs/avaliacao-agente.json — estender, não perder."""
    from src.agent.avaliar import CASOS as LEGADO

    legados = {c.rotulo_legado for c in suite.CASOS if c.rotulo_legado}
    assert {rotulo for rotulo, *_ in LEGADO} <= legados


# --------------------------------------------------------------------------- #
# coerência entre a suíte e o agente que ela mede
# --------------------------------------------------------------------------- #
def test_casos_que_exigem_recusa_sao_detectados_pelo_detector():
    for caso in suite.CASOS:
        if caso.exige_recusa:
            assert detectar_recusa(caso.pergunta) is not None, (
                f"{caso.id}: exige recusa mas o detector de escopo não dispara")


def test_casos_com_erro_de_ferramenta_chegam_na_ferramenta(repo):
    """Uma pergunta pré-emptida pelo detector nunca chama a ferramenta que o caso espera."""
    for caso in suite.CASOS:
        if not caso.exige_erro_ferramenta:
            continue
        assert detectar_recusa(caso.pergunta) is None, (
            f"{caso.id}: o detector de escopo intercepta a pergunta, então "
            f"{caso.ferramenta} nunca é chamada e a expectativa é insatisfazível")
        args = {k: (v[0] if isinstance(v, tuple) else v)
                for k, v in caso.argumentos.items()}
        if caso.ferramenta == "query_data":
            args.setdefault("agregacao", "media")
        saida = tools.executar(repo, caso.ferramenta, args)
        assert "erro" in saida, (
            f"{caso.id}: {caso.ferramenta}({args}) não devolve erro")


def test_casos_sem_exige_recusa_nao_sao_interceptados():
    """Se o detector dispara sem o caso pedir, o caso mede o detector, não o modelo."""
    for caso in suite.CASOS:
        if caso.exige_recusa:
            continue
        recusa = detectar_recusa(caso.pergunta)
        assert recusa is None, (
            f"{caso.id}: detector dispara '{recusa.categoria}' sem o caso esperar")


# --------------------------------------------------------------------------- #
# comparação de argumentos
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("esperado,recebido,ok", [
    ({"mes": 12}, {"mes": 12}, True),
    ({"mes": 12}, {"mes": "dezembro"}, True),          # nome do mês vira número
    ({"mes": 12}, {"mes": "Dezembro"}, True),
    ({"mes": 3}, {"mes": "março"}, True),              # acento normalizado
    ({"mes": 12}, {"mes": 11}, False),
    ({"mes": (1, 13)}, {"mes": 13}, True),             # "janeiro do ano que vem"
    ({"loja": "Tech Center"}, {"loja": "tech center"}, True),
    ({"loja": "Tech Center"}, {"loja": "Joias Elegance"}, False),
    ({"variacao_fluxo_pct": -10}, {"variacao_fluxo_pct": -10.0}, True),
    ({"metrica": "vendas_m2"}, {}, False),             # chave ausente é erro
    ({"metrica": "vendas_m2"}, {"metrica": "vendas_m2", "loja": None}, True),
])
def test_comparar_argumentos(esperado, recebido, ok):
    assert comparar_argumentos(esperado, recebido)[0] is ok


def test_comparar_argumentos_nomeia_a_chave_errada():
    ok, erradas = comparar_argumentos({"metrica": "vendas_m2", "mes": 12},
                                      {"metrica": "vendas_m2", "mes": 1})
    assert not ok and erradas == ["mes"]


# --------------------------------------------------------------------------- #
# a chamada descartada em silêncio
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("texto", [
    '<tool_call>{"name": "query_data"}</tool_call>',
    '<|tool_call|>query_data',
    '{"name": "forecast_sales", "arguments": {}}',
    '```json\n{"name": "event_effect"}\n```',
    'vou chamar query_data(metrica="vendas_m2")',
    '<function=scenario_impact>',
])
def test_marca_de_chamada_detecta_a_chamada_perdida(texto):
    assert marca_de_chamada(texto) is not None


@pytest.mark.parametrize("texto", [
    "A loja com maior venda por m² em dezembro foi Joias Elegance.",
    "Não tenho como afirmar acurácia de previsão: há um único ciclo sazonal.",
    "",
])
def test_marca_de_chamada_nao_dispara_em_prosa(texto):
    assert marca_de_chamada(texto) is None


# --------------------------------------------------------------------------- #
# validade de esquema
# --------------------------------------------------------------------------- #
def test_validar_gramatica_aceita_decisao_bem_formada():
    ok, _ = validar_gramatica(
        '{"acao": "chamar_ferramenta", "ferramenta": "event_effect", '
        '"argumentos": {"mes": 12}}', tools.ESPECIFICACOES)
    assert ok


def test_validar_gramatica_aceita_resposta_final():
    ok, _ = validar_gramatica('{"acao": "responder", "resposta": "ok"}',
                              tools.ESPECIFICACOES)
    assert ok


@pytest.mark.parametrize("conteudo", [
    "isto nao e json",
    '{"acao": "chamar_ferramenta", "ferramenta": "nao_existe", "argumentos": {}}',
    '{"acao": "voar"}',
])
def test_validar_gramatica_rejeita(conteudo):
    assert not validar_gramatica(conteudo, tools.ESPECIFICACOES)[0]


def test_validar_chamada_confere_o_schema_da_ferramenta():
    assert validar_chamada("event_effect", {"mes": 12}, tools.ESPECIFICACOES)[0]
    assert not validar_chamada("event_effect", {"mes": 99}, tools.ESPECIFICACOES)[0]
    assert not validar_chamada("nao_existe", {}, tools.ESPECIFICACOES)[0]


# --------------------------------------------------------------------------- #
# agregação
# --------------------------------------------------------------------------- #
def test_taxa_ignora_o_que_nao_se_aplica():
    linhas = [{"x": True}, {"x": False}, {"x": None}]
    assert _taxa(linhas, "x") == {"acertos": 1, "n": 2, "pct": 50.0}


def test_taxa_sem_caso_aplicavel_nao_inventa_percentual():
    assert _taxa([{"x": None}], "x") == {"acertos": 0, "n": 0, "pct": None}


@pytest.mark.parametrize("valores,p,esperado", [
    ([1, 2, 3, 4], 0.50, 2.5),
    ([1, 2, 3, 4], 0.95, 3.85),
    ([7.0], 0.95, 7.0),
    ([], 0.50, None),
])
def test_percentil(valores, p, esperado):
    assert _percentil(valores, p) == esperado


def test_agregar_conta_descartes_e_categorias():
    linhas = [
        {"categoria": "ferramenta", "segundos": 1.0, "ferramenta_ok": True,
         "argumentos_ok": True, "esquema_ok": True, "groundedness_ok": True,
         "concluiu": True, "expectativas_ok": True, "sucesso": True,
         "descarte_silencioso": 0, "intervencoes_guardrail": 0,
         "tokens_por_segundo_mediana": 20.0},
        {"categoria": "ferramenta", "segundos": 3.0, "ferramenta_ok": False,
         "argumentos_ok": None, "esquema_ok": True, "groundedness_ok": True,
         "concluiu": True, "expectativas_ok": True, "sucesso": False,
         "descarte_silencioso": 2, "intervencoes_guardrail": 1,
         "tokens_por_segundo_mediana": 10.0},
    ]
    r = agregar(linhas)
    assert r["descartes_silenciosos"] == 2 and r["casos_com_descarte"] == 1
    assert r["tool_selection"] == {"acertos": 1, "n": 2, "pct": 50.0}
    assert r["argument_exact_match"]["n"] == 1
    assert r["latencia_p50_s"] == 2.0
    assert r["por_categoria"]["ferramenta"]["n"] == 2


# --------------------------------------------------------------------------- #
# idioma
# --------------------------------------------------------------------------- #
def test_em_portugues():
    assert em_portugues(
        "A loja que mais vendeu por metro quadrado no ano foi a Joias Elegance, "
        "com base nos dados das dez lojas.") is True
    assert em_portugues(
        "The store with the highest sales per square meter for the year was "
        "Joias Elegance, based on the data we have.") is False
    assert em_portugues("ok") is None
