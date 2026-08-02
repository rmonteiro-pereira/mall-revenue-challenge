"""Hierarquia da resposta: a regra é reorganizar sem remover.

A segunda rodada de uso reprovou o agente por ser correto e ilegível — o número pedido
sumia no meio das ressalvas. O conserto move peso; e a tentação óbvia de quem move peso
é aliviar cortando conteúdo, que destruiria o que há de melhor no projeto.

Estes testes existem para tornar esse corte impossível de passar despercebido.
"""

from __future__ import annotations

import pytest

from src.agent import tools
from src.agent.agent import Agente
from src.agent.apresentacao import MARCA_DESTAQUE, separar
from src.agent.cli import ROTEIRO
from src.agent.loader import Repositorio


@pytest.fixture(scope="module")
def repo() -> Repositorio:
    r = Repositorio(forcar_fixture=True)
    r.fato
    return r


@pytest.fixture
def agente(repo) -> Agente:
    return Agente(repo=repo, modo="offline")


PERGUNTAS = [p for _, p in ROTEIRO]


# --------------------------------------------------------------------------- #
# o invariante que não pode cair: nada foi removido
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("pergunta", PERGUNTAS)
def test_toda_ressalva_do_payload_continua_alcancavel(agente, pergunta):
    """Cada ressalva ou está na resposta, ou é de sessão, ou é ordem para o modelo.

    Nenhuma quarta possibilidade. Uma ressalva que suma das três é conteúdo perdido —
    exatamente o que o mandato proíbe.

    **O terceiro ramo confere contra `tools.RESSALVAS_DE_INSTRUCAO`, não contra o
    payload.** Perguntar ao payload se aquilo era instrução era tautologia: a mesma
    declaração que removia a ressalva satisfazia a asserção que deveria impedir a
    remoção. Uma revisão adversarial provou o furo três vezes com a suíte verde. A
    constante é lista fechada, então reclassificar conteúdo como instrução agora
    reprova aqui — e `_envelope` nem chega a montar o payload.
    """
    turno = agente.responder(pergunta)
    comp = turno.apresentacao
    assert comp is not None

    # As duas superfícies REALMENTE exibidas, mais a lista fechada de ordens ao modelo.
    # Nenhuma delas vem do payload sob teste: o payload não pode ser testemunha de si.
    cabecalho = tools.ressalvas_de_sessao(agente.repo)

    for passo in turno.passos:
        for r in passo.ressalvas:
            alcancavel = (r in turno.resposta
                          or r in cabecalho
                          or r in tools.RESSALVAS_DE_INSTRUCAO)
            assert alcancavel, f"ressalva perdida em '{pergunta}':\n{r}"


def test_reclassificar_conteudo_como_instrucao_e_recusado(repo):
    """O ataque que a revisão adversarial usou três vezes, agora barrado na origem.

    Sem este fechamento, marcar uma ressalva de conteúdo como `de_instrucao` a apagava
    da resposta, do cabeçalho e do bloco subordinado — com a suíte inteira verde.
    """
    conteudo = ("O multiplicador vem de UMA observação por mês (média de 10 lojas "
                "naquele mês). Não há erro-padrão temporal para ele.")
    assert conteudo not in tools.RESSALVAS_DE_INSTRUCAO

    with pytest.raises(ValueError, match="RESSALVAS_DE_INSTRUCAO"):
        tools._envelope(repo, "query_data", {}, {"v": 1},
                    ressalvas=[conteudo], de_instrucao=[conteudo])


def test_a_lista_de_instrucoes_nao_cresce_sem_querer(repo):
    """Instrução é ordem de serviço, não ressalva. Se a lista inchar, algo se perdeu.

    Foi de 1 para 2 quando a projeção passou a ser sempre para frente. A segunda manda
    o modelo dizer de que ano é o ponto ("Janeiro (ano+1)"), e é ordem de serviço pelo
    mesmo motivo da primeira: o CONTEÚDO — qual é o último mês observado, que todo ponto
    vem depois dele, e o bloco `ajuste_no_ano_observado` para o que é ajuste — está nas
    premissas, visível na tela. O que some é só o imperativo endereçado ao modelo.

    O número aqui é o pedágio: crescer esta lista é remover texto da entrega, e tem que
    custar um teste vermelho e uma justificativa escrita, não passar de carona.
    """
    assert len(tools.RESSALVAS_DE_INSTRUCAO) == 2, (
        "cada string aqui some da tela do usuário. Crescer esta lista é remover "
        "conteúdo da entrega, e tem que ser uma decisão explícita, não um efeito.")


@pytest.mark.parametrize("pergunta", PERGUNTAS)
def test_escopos_sao_subconjuntos_das_ressalvas(agente, pergunta):
    """`de_sessao` e `de_instrucao` classificam — não podem introduzir texto novo."""
    turno = agente.responder(pergunta)
    for passo in turno.passos:
        todas = set(passo.saida.get("ressalvas") or ())
        for chave in ("ressalvas_de_sessao", "ressalvas_de_instrucao"):
            assert set(passo.saida.get(chave) or ()) <= todas, chave


# --------------------------------------------------------------------------- #
# o defeito que motivou tudo
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("pergunta", PERGUNTAS)
def test_o_aviso_de_procedencia_nao_sai_duas_vezes(agente, repo, pergunta):
    """Ele saía como citação no topo E como primeiro item da lista, em toda resposta.

    Mesma classe do que a CH-2 já guarda em
    `test_nota_da_ch1_nao_duplica_o_aviso_de_reproducao`.
    """
    aviso = repo.procedencia.aviso
    assert aviso, "a fixture deveria produzir aviso de procedência"
    assert agente.responder(pergunta).resposta.count(aviso) == 0, (
        "o aviso de procedência é ressalva de SESSÃO: aparece no cabeçalho, "
        "uma vez, não dentro de cada resposta")


@pytest.mark.parametrize("pergunta", PERGUNTAS)
def test_ordem_de_servico_nao_vaza_para_o_leitor(agente, pergunta):
    """'OBRIGATÓRIO verbalizar as premissas' é ordem para o modelo, não texto de tela."""
    turno = agente.responder(pergunta)
    for passo in turno.passos:
        for instrucao in passo.saida.get("ressalvas_de_instrucao") or ():
            assert instrucao not in turno.resposta, instrucao


@pytest.mark.parametrize("pergunta", PERGUNTAS)
def test_o_destaque_nao_se_repete_na_lista(agente, pergunta):
    """Promover a ressalva principal não pode deixar uma cópia dela embaixo."""
    comp = agente.responder(pergunta).apresentacao
    if not comp.destaque:
        return
    for bloco in comp.blocos:
        assert comp.destaque not in bloco.itens, bloco.rubrica


# --------------------------------------------------------------------------- #
# a resposta primeiro
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("pergunta", PERGUNTAS)
def test_a_resposta_comeca_pela_resposta(agente, pergunta):
    """Nada de aviso, citação ou preâmbulo antes da manchete."""
    turno = agente.responder(pergunta)
    assert turno.resposta.startswith(turno.apresentacao.manchete.strip())
    assert not turno.resposta.lstrip().startswith(">")
    assert not turno.resposta.lstrip().startswith("**Ressalvas")
    assert not turno.resposta.lstrip().startswith(MARCA_DESTAQUE)


def test_descritiva_cabe_em_duas_frases(agente):
    """O caso que abriu o relato: 566 caracteres para dizer uma loja e um valor."""
    turno = agente.responder("Qual loja teve a maior venda por m² em dezembro?")
    assert len(turno.resposta) < 300, turno.resposta
    assert turno.apresentacao.blocos == []


def test_projecao_destaca_a_premissa_principal(agente):
    """A premissa que muda a decisão sobe; as outras continuam, subordinadas."""
    turno = agente.responder("Projete as vendas de janeiro do ano que vem.")
    comp = turno.apresentacao
    premissas = turno.passos[0].saida["resultado"]["premissas"]

    assert comp.destaque == turno.passos[0].saida["resultado"]["premissa_principal"]
    assert comp.destaque in premissas, "o destaque tem que ser uma das premissas reais"
    subordinadas = [i for b in comp.blocos for i in b.itens]
    assert len(subordinadas) == len(premissas) - 1 + 1  # -destaque +ressalva do R²


def test_evento_mantem_o_confundimento_em_destaque(agente):
    """Quando a pergunta é sobre o evento, o confundimento é a resposta, não rodapé."""
    comp = agente.responder("Qual foi o impacto do Natal nas vendas?").apresentacao
    assert comp.destaque and "colineares" in comp.destaque


# --------------------------------------------------------------------------- #
# cabeçalho da sessão
# --------------------------------------------------------------------------- #
def test_cabecalho_conhece_a_fixture_antes_da_primeira_pergunta(repo):
    """A procedência carrega sob demanda; o cabeçalho não pode calar por causa disso."""
    virgem = Repositorio(forcar_fixture=True)
    assert virgem.procedencia.aviso is None, "pré-condição: nada carregado ainda"
    sessao = tools.ressalvas_de_sessao(virgem)
    assert any("fixture" in r for r in sessao)
    assert any(r == tools.PREMISSA_MES_EVENTO for r in sessao)


def test_aviso_de_procedencia_e_estavel_entre_artefatos(repo):
    """Ele enumerava os artefatos carregados, então mudava de texto a cada pergunta.

    Duas variantes quase iguais do mesmo aviso na tela lêem como dois avisos.
    """
    antes = repo.procedencia.aviso
    repo.modelo_sazonal
    repo.serie_mensal
    assert repo.procedencia.aviso == antes


def test_separar_tolera_payload_sem_os_campos_de_escopo():
    """Payload antigo, sem classificação, cai no comportamento anterior: tudo específico."""
    from src.agent.contratos import Passo

    passo = Passo("x", {}, {"ressalvas": ["a", "b"]})
    especificas, sessao = separar([passo])
    assert especificas == ["a", "b"] and sessao == []
