"""O laço do agente como grafo de estado, e o que o framework NÃO faz por ele.

Dois tipos de teste aqui, e o segundo é o que importa para a entrega:

1. O grafo tem a forma que o desenho diz — os nós existem, as arestas condicionais
   só apontam para destinos declarados, e o LangGraph é mesmo quem está executando.
2. **O verificador de proveniência continua interceptando toda resposta**, e a
   refação dele é uma aresta de volta com critério de parada. Nenhum framework de
   agente confere se o numeral saiu de uma ferramenta; trocar o orquestrador não
   pode poder remover a camada 3 por descuido.
"""

from __future__ import annotations

import pytest

from src.agent import grafo
from src.agent.agent import Agente
from src.agent.contratos import ChamadaFerramenta, RespostaLLM, SemCredencial
from src.agent.guardrail import Veredito
from src.agent.loader import Repositorio


@pytest.fixture(scope="module")
def repo():
    return Repositorio(forcar_fixture=True)


class LLMFalso:
    """Devolve respostas roteirizadas, contando as chamadas."""

    def __init__(self, respostas, erro=None):
        self.respostas = list(respostas)
        self.erro = erro
        self.mensagens_recebidas: list[list[dict]] = []

        class _Cfg:
            descricao = "falso:teste"

        self.config = _Cfg()

    def conversar(self, mensagens, ferramentas):
        self.mensagens_recebidas.append(list(mensagens))
        if self.erro is not None:
            raise self.erro
        return self.respostas.pop(0)


# --------------------------------------------------------------------------- #
# a forma do grafo
# --------------------------------------------------------------------------- #
def test_o_langgraph_e_quem_esta_executando():
    """Se o pacote sumir, o motor de reserva assume — mas a entrega declara LangGraph,
    e uma entrega que diz "usa LangGraph" enquanto roda o fallback é uma mentira que
    passa em todos os outros testes."""
    assert grafo.USANDO_LANGGRAPH is True
    assert grafo.GRAFO is not None


def test_os_cinco_nos_do_desenho_existem():
    assert set(grafo.NOS) == {"preparar", "consultar_modelo", "executar_ferramentas",
                              "verificar_proveniencia", "corrigir"}
    assert grafo.ENTRADA == "preparar"


def test_toda_aresta_aponta_para_no_existente_ou_para_o_fim():
    """Uma aresta condicional que devolve um nome que não existe só falha em execução,
    no ramo raro — que é sempre o ramo do erro."""
    assert set(grafo.ARESTAS) == set(grafo.NOS)
    for origem, destino in grafo.ARESTAS.items():
        alvos = {destino} if isinstance(destino, str) else grafo._alvos(origem)
        for alvo in alvos:
            assert alvo == grafo.FIM or alvo in grafo.NOS, (origem, alvo)


def test_o_verificador_de_proveniencia_e_um_no_do_grafo():
    """O argumento central da entrega, fixado como estrutura e não como comentário."""
    assert "verificar_proveniencia" in grafo.NOS
    # e ele é alcançável a partir do nó do modelo, sem passar por ferramenta
    estado = grafo.EstadoDoTurno(pergunta="x", mensagens=[{"role": "assistant"}])
    assert grafo.apos_o_modelo(estado) == "verificar_proveniencia"


def test_a_refacao_do_guardrail_e_uma_aresta_de_volta_com_parada():
    reprovado = Veredito(ok=False)
    andando = grafo.EstadoDoTurno(pergunta="x", veredito=reprovado, tentativas=1)
    assert grafo.apos_a_verificacao(andando) == "corrigir"
    esgotado = grafo.EstadoDoTurno(
        pergunta="x", veredito=reprovado, tentativas=grafo.MAX_TENTATIVAS_GUARDRAIL)
    assert grafo.apos_a_verificacao(esgotado) == grafo.FIM
    aprovado = grafo.EstadoDoTurno(pergunta="x", veredito=Veredito(ok=True))
    assert grafo.apos_a_verificacao(aprovado) == grafo.FIM


def test_o_teto_de_iteracoes_corta_o_ciclo_da_ferramenta():
    assert grafo.apos_as_ferramentas(
        grafo.EstadoDoTurno(pergunta="x", ida=grafo.MAX_ITERACOES)) == grafo.FIM
    assert grafo.apos_as_ferramentas(
        grafo.EstadoDoTurno(pergunta="x", ida=1)) == "consultar_modelo"


def test_o_estado_recusa_campo_que_ninguem_le():
    """`TypedDict` deixaria um nó escrever `resposta_final` em silêncio."""
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        grafo.EstadoDoTurno(pergunta="x", resposta_final="oi")


# --------------------------------------------------------------------------- #
# o turno inteiro, pelo grafo
# --------------------------------------------------------------------------- #
def test_turno_com_ferramenta_percorre_os_quatro_nos(repo):
    cliente = LLMFalso([
        RespostaLLM(chamadas=[ChamadaFerramenta("c1", "event_effect", {"mes": 12})]),
        RespostaLLM(texto="Dezembro roda a 1,435x a média anual."),
    ])
    turno = Agente(repo=repo, modo="online", cliente=cliente).responder(
        "Qual o efeito de dezembro?")
    assert turno.ferramentas_usadas == ["event_effect"]
    assert turno.veredito.ok and turno.tentativas == 1


def test_o_ciclo_de_refacao_devolve_a_instrucao_ao_modelo(repo):
    cliente = LLMFalso([
        RespostaLLM(chamadas=[ChamadaFerramenta("c1", "event_effect", {"mes": 12})]),
        RespostaLLM(texto="O Natal sozinho vale 41,3% do ano."),
        RespostaLLM(texto="Dezembro roda a 1,435x a média anual, com o evento Natal."),
    ])
    turno = Agente(repo=repo, modo="online", cliente=cliente).responder(
        "Qual o efeito de dezembro?")
    assert turno.tentativas == 2 and turno.veredito.ok
    assert turno.bloqueios and "41,3" in turno.bloqueios[0]["orfaos"][0]
    correcao = cliente.mensagens_recebidas[-1][-1]["content"]
    assert "BLOQUEADO" in correcao


def test_credencial_invalida_no_meio_do_turno_degrada_para_offline(repo):
    """`detectar_config()` confere presença, não validade. O grafo marca `degradou`;
    quem sabe o que fazer com isso é o agente, porque é ele quem tem os dois caminhos."""
    agente = Agente(repo=repo, modo="online",
                    cliente=LLMFalso([], erro=SemCredencial("chave recusada")))
    turno = agente.responder("Qual o efeito de dezembro?")
    assert turno.modo == "offline"
    assert agente.modo == "offline" and agente.cliente is None
    assert agente.aviso_modo == "chave recusada"


def test_erro_de_transporte_nao_vira_alarme_falso_do_guardrail(repo):
    """Os dígitos de "respondeu 500" viravam órfãos, e a tela mostrava o guardrail
    bloqueando logo abaixo do erro."""
    agente = Agente(repo=repo, modo="online",
                    cliente=LLMFalso([], erro=RuntimeError("respondeu 500")))
    turno = agente.responder("Qual o efeito de dezembro?")
    assert turno.erro and turno.veredito.ok
    assert "nada a conferir" in turno.veredito.mensagem


def test_modelo_que_so_pede_ferramenta_para_no_teto(repo):
    cliente = LLMFalso([
        RespostaLLM(chamadas=[ChamadaFerramenta(f"c{i}", "event_effect", {"mes": 12})])
        for i in range(grafo.MAX_ITERACOES + 2)
    ])
    turno = Agente(repo=repo, modo="online", cliente=cliente).responder("e dezembro?")
    assert turno.erro == "max_iteracoes"
    assert len(turno.passos) == grafo.MAX_ITERACOES


# --------------------------------------------------------------------------- #
# os dois motores dão o mesmo turno
# --------------------------------------------------------------------------- #
def _roteiro():
    return [
        RespostaLLM(chamadas=[ChamadaFerramenta("c1", "event_effect", {"mes": 12})]),
        RespostaLLM(texto="O Natal sozinho vale 41,3% do ano."),
        RespostaLLM(texto="Dezembro roda a 1,435x a média anual, com o evento Natal."),
    ]


def test_o_motor_de_reserva_produz_o_mesmo_turno(repo, monkeypatch):
    """O fallback não é uma segunda implementação do laço: é outro motor sobre as
    MESMAS funções e as MESMAS arestas. Este teste é o que garante isso — se alguém
    puser regra num dos dois, os turnos deixam de bater."""
    com_framework = Agente(repo=repo, modo="online",
                           cliente=LLMFalso(_roteiro())).responder("e dezembro?")

    monkeypatch.setattr(grafo, "GRAFO", None)
    sem_framework = Agente(repo=repo, modo="online",
                           cliente=LLMFalso(_roteiro())).responder("e dezembro?")

    assert com_framework.resposta == sem_framework.resposta
    assert com_framework.tentativas == sem_framework.tentativas
    assert com_framework.ferramentas_usadas == sem_framework.ferramentas_usadas
    assert ([b["orfaos"] for b in com_framework.bloqueios]
            == [b["orfaos"] for b in sem_framework.bloqueios])
    assert com_framework.veredito.ok == sem_framework.veredito.ok


def test_o_offline_nao_depende_do_grafo(repo, monkeypatch):
    """`offline.py` roda sem LLM, sem rede e sem orquestrador. Se ele passar a
    depender do grafo, a promessa "roda em clone limpo" fica refém de um pacote."""
    monkeypatch.setattr(grafo, "GRAFO", None)
    monkeypatch.setattr(grafo, "NOS", {})
    turno = Agente(repo=repo, modo="offline").responder("Qual o efeito de dezembro?")
    assert turno.modo == "offline" and turno.veredito.ok
    assert turno.ferramentas_usadas
