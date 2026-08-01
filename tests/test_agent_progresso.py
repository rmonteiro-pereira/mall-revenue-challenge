"""O gancho de progresso do turno.

Por que ele existe, medido em 01/08 sobre `qwen3.6:27b`, cinco perguntas do roteiro:
30 a 50 segundos por pergunta, **todo** em geração. As ferramentas somaram 0,05s e o
guardrail não mandou refazer nenhuma vez — não havia laço a enxugar. O que dava para
consertar era a tela, que girava três frases num timer de 2,5s: parecia progresso e
não sabia de nada.

Estes testes guardam duas coisas. Que os marcos correspondem a fatos do turno, e —
mais importante — que o gancho é **inerte**: quem não passa `ao_progredir` recebe
exatamente o comportamento anterior. Um gancho de observabilidade que muda o resultado
observado não serve para diagnosticar nada.
"""

from __future__ import annotations

import pytest

from src.agent.agent import Agente
from src.agent.llm import ChamadaFerramenta, RespostaLLM
from src.agent.loader import Repositorio


class LLMFalso:
    """Respostas roteirizadas — o caminho online sem chave e sem rede.

    Duplicado de `test_agent_end_to_end.py` de propósito: `tests/` não é pacote, e
    inventar um só para compartilhar 8 linhas custaria mais do que repeti-las.
    """

    def __init__(self, respostas: list[RespostaLLM]) -> None:
        self.respostas = list(respostas)

        class _Cfg:
            descricao = "falso:teste"

        self.config = _Cfg()

    def conversar(self, mensagens, ferramentas):
        return self.respostas.pop(0)


@pytest.fixture(scope="module")
def repo() -> Repositorio:
    r = Repositorio(forcar_fixture=True)
    r.fato
    return r


def _colher(agente: Agente, pergunta: str) -> tuple[list[dict], object]:
    vistos: list[dict] = []
    turno = agente.responder(pergunta, ao_progredir=vistos.append)
    return vistos, turno


# --------------------------------------------------------------------------- #
# o gancho não pode alterar o que observa
# --------------------------------------------------------------------------- #
def test_sem_gancho_o_turno_e_o_mesmo(repo):
    pergunta = "Qual foi o impacto do Natal nas vendas?"
    com = Agente(repo=repo, modo="offline").responder(pergunta, ao_progredir=lambda _: None)
    sem = Agente(repo=repo, modo="offline").responder(pergunta)
    assert com.resposta == sem.resposta
    assert com.veredito.ok == sem.veredito.ok
    assert com.ferramentas_usadas == sem.ferramentas_usadas


def test_consumidor_que_estoura_nao_derruba_o_turno(repo):
    """Socket fechado, aba fechada, cliente que saiu: a resposta já está sendo computada."""
    def explode(_marco):
        raise RuntimeError("o cliente sumiu")

    turno = Agente(repo=repo, modo="offline").responder(
        "Qual loja teve a maior venda por m² em dezembro?", ao_progredir=explode)
    assert turno.veredito.ok
    assert turno.resposta.strip()


def test_marcos_ficam_no_turno_mesmo_sem_ouvinte(repo):
    """Quem não escuta o stream — CLI, testes, painel — ainda vê onde o tempo foi."""
    turno = Agente(repo=repo, modo="offline").responder("Projete as vendas de janeiro.")
    eventos = [m["evento"] for m in turno.marcos]
    assert eventos[0] == "inicio"
    assert "ferramenta" in eventos


# --------------------------------------------------------------------------- #
# os marcos descrevem o turno que de fato aconteceu
# --------------------------------------------------------------------------- #
def test_offline_anuncia_intencao_e_ferramenta(repo):
    vistos, turno = _colher(Agente(repo=repo, modo="offline"),
                            "Qual foi o impacto do Natal nas vendas?")
    eventos = [m["evento"] for m in vistos]
    assert eventos[0] == "inicio"
    assert eventos[-1] == "fim"
    assert "intencao_classificada" in eventos

    ferramentas = [m["nome"] for m in vistos if m["evento"] == "ferramenta"]
    assert ferramentas == turno.ferramentas_usadas


def test_o_relogio_dos_marcos_nao_anda_para_tras(repo):
    vistos, _ = _colher(Agente(repo=repo, modo="offline"),
                        "E se uma campanha aumentar o fluxo em 15% em março?")
    tempos = [m["em_segundos"] for m in vistos]
    assert tempos == sorted(tempos)


def test_recusa_e_anunciada_com_a_categoria(repo):
    vistos, turno = _colher(Agente(repo=repo, modo="offline"),
                            "Qual será a inflação no ano que vem?")
    recusas = [m for m in vistos if m["evento"] == "recusa_detectada"]
    assert len(recusas) == 1
    assert recusas[0]["categoria"] == turno.recusa


# --------------------------------------------------------------------------- #
# caminho online: é onde os 30-50 segundos moram
# --------------------------------------------------------------------------- #
def test_online_distingue_a_ida_que_escolhe_da_que_redige(repo):
    """A medição mostrou 2 idas por turno, e a segunda sendo sempre a cara.

    Dizer QUAL das duas está rodando é a informação que a tela precisa: 'escolhendo
    ferramenta' e 'redigindo' são esperas de duração muito diferente.
    """
    cliente = LLMFalso([
        RespostaLLM(chamadas=[ChamadaFerramenta("c1", "event_effect", {"mes": 12})]),
        # 1,435 é o multiplicador que a FIXTURE devolve. Estava 1,3649 — o valor medido
        # sobre a base real, que a fixture não reproduz. Passava por um furo da regex
        # do guardrail: "1,3649x" era truncado para "1", e a tolerância de um inteiro
        # é ±0,5, então casava com 1,435. Ver CONTRATO-ISSUES #24.
        RespostaLLM(texto="Dezembro roda a 1,435x a média anual."),
    ])
    vistos, _ = _colher(Agente(repo=repo, modo="online", cliente=cliente),
                        "Qual o efeito de dezembro?")

    idas = [m for m in vistos if m["evento"] == "consultando_modelo"]
    assert [m["ida"] for m in idas] == [1, 2]
    assert idas[0]["proposito"] == "escolher ferramenta"
    assert idas[1]["proposito"] == "redigir"

    # A ferramenta é anunciada entre as duas idas — é o instante em que o avaliador
    # vê, ao vivo, que a resposta está sendo montada a partir de ferramenta.
    ordem = [m["evento"] for m in vistos]
    assert ordem.index("ferramenta") > ordem.index("consultando_modelo")
    assert ordem.index("ferramenta") < len(ordem) - 1


def test_online_anuncia_o_guardrail_reprovando(repo):
    """A intervenção da camada 3, ao vivo — antes ela só aparecia no painel, no fim."""
    cliente = LLMFalso([
        RespostaLLM(chamadas=[ChamadaFerramenta("c1", "event_effect", {"mes": 12})]),
        RespostaLLM(texto="O Natal sozinho vale 41,3% do ano."),
        RespostaLLM(texto="Dezembro roda a 1,435x a média anual, com o evento Natal."),
    ])
    vistos, turno = _colher(Agente(repo=repo, modo="online", cliente=cliente),
                            "Qual o efeito de dezembro?")

    reprovas = [m for m in vistos if m["evento"] == "guardrail_reprovou"]
    assert len(reprovas) == len(turno.bloqueios) == 1
    assert reprovas[0]["orfaos"], "a reprova tem que dizer QUAIS números ficaram sem origem"
    assert turno.veredito.ok, "a resposta refeita foi aprovada"
