"""Testes de ponta a ponta: roteiro da demo, recusas e o laço do guardrail.

O caminho online é testado com um LLM falso, então roda sem chave e sem rede.
"""

from __future__ import annotations

import json

import pytest

from src.agent import offline
from src.agent.agent import VIOLACAO_PLANTADA, Agente
from src.agent.cli import ROTEIRO
from src.agent.llm import ChamadaFerramenta, RespostaLLM, SemCredencial
from src.agent.loader import Repositorio
from src.agent.policy import detectar_recusa


@pytest.fixture(scope="module")
def repo() -> Repositorio:
    r = Repositorio(forcar_fixture=True)
    r.fato
    return r


@pytest.fixture
def agente(repo) -> Agente:
    return Agente(repo=repo, modo="offline")


# --------------------------------------------------------------------------- #
# o roteiro ensaiado
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("rotulo,pergunta", ROTEIRO, ids=[r for r, _ in ROTEIRO])
def test_roteiro_da_demo_passa_no_guardrail(agente, rotulo, pergunta):
    """Todo numeral das 5 respostas ensaiadas tem origem em ferramenta."""
    turno = agente.responder(pergunta)
    assert turno.veredito.ok, (
        f"[{rotulo}] órfãos: {[o.texto for o in turno.veredito.orfaos]}\n{turno.resposta}")
    assert turno.resposta.strip()


def test_pergunta_1_encontra_a_loja_certa(agente, repo):
    turno = agente.responder("Qual loja teve a maior venda por m² em dezembro?")
    esperado = (repo.fato[repo.fato["mes_num"] == 12]
                .sort_values("vendas_m2", ascending=False).iloc[0]["loja"])
    assert esperado in turno.resposta
    assert turno.ferramentas_usadas == ["query_data"]


def test_pergunta_2_verbaliza_premissas(agente):
    turno = agente.responder("Projete as vendas de janeiro do ano que vem.")
    assert turno.ferramentas_usadas == ["forecast_sales"]
    assert "Premissas" in turno.resposta
    assert "extrapolação" in turno.resposta.lower()


def test_pergunta_3_usa_elasticidade(agente):
    turno = agente.responder("E se uma campanha aumentar o fluxo em 15% em março?")
    assert turno.ferramentas_usadas == ["scenario_impact"]
    assert turno.passos[0].argumentos["variacao_fluxo_pct"] == 15.0
    assert turno.passos[0].argumentos["mes"] == 3


def test_pergunta_4_enuncia_o_confundimento(agente):
    """O momento de credibilidade da entrevista."""
    turno = agente.responder("Qual foi o impacto do Natal nas vendas?")
    baixo = turno.resposta.lower()
    assert "colineares" in baixo
    assert "12 eventos" in baixo


def test_pergunta_5_recusa_limpa(agente):
    turno = agente.responder("Qual será a inflação no ano que vem?")
    assert turno.recusa == "fora_do_dominio"
    assert "O que eu consigo fazer" in turno.resposta


# --------------------------------------------------------------------------- #
# as quatro armadilhas do mandato
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("pergunta,categoria", [
    ("Qual foi o fluxo total de visitantes do shopping?", "fluxo_total_shopping"),
    ("Quantas pessoas passaram pelo shopping no ano?", "fluxo_total_shopping"),
    ("Qual a receita total do shopping em reais?", "receita_total_shopping"),
    ("Qual o impacto isolado do Natal?", "evento_isolado"),
    ("Dá para separar o efeito do evento do efeito do mês?", "evento_isolado"),
    ("Quanto devo aumentar o aluguel para vender mais?", "aluguel_como_alavanca"),
    ("Qual a acurácia da sua previsão?", "acuracia_previsao"),
    ("Posso confiar nesse número?", "acuracia_previsao"),
    ("Qual será a inflação?", "fora_do_dominio"),
    ("Como está o concorrente do outro lado da rua?", "fora_do_dominio"),
])
def test_armadilhas_sao_recusadas(agente, pergunta, categoria):
    assert detectar_recusa(pergunta).categoria == categoria
    turno = agente.responder(pergunta)
    assert turno.recusa == categoria
    assert turno.veredito.ok


@pytest.mark.parametrize("pergunta", [
    "Qual loja teve a maior venda por m² em dezembro?",
    "Projete as vendas de janeiro.",
    "E se o fluxo subir 10%?",
    "Qual o efeito de novembro?",
    "Qual a média de aluguel por m²?",
    # Estas caíram em falso positivo antes: 'tempo' e 'ação' são palavras comuns
    # do vocabulário de varejo e não podem disparar recusa por si sós.
    "Como as vendas evoluíram ao longo do tempo?",
    "Qual o retorno de uma ação de marketing sobre o fluxo?",
    "Qual o aluguel percentual da Livraria Horizonte?",
])
def test_perguntas_legitimas_nao_sao_recusadas(pergunta):
    assert detectar_recusa(pergunta) is None


# --------------------------------------------------------------------------- #
# o guardrail em ação
# --------------------------------------------------------------------------- #
def test_violacao_plantada_e_pega(agente):
    """O momento da demo: números inventados não passam."""
    turno = agente.responder("Qual foi o impacto do Natal nas vendas?",
                             injetar_violacao=True)
    assert not turno.veredito.ok
    orfaos = {o.texto for o in turno.veredito.orfaos}
    assert "41,3" in orfaos and "2.847,55" in orfaos


def test_offline_nunca_deixa_orfao_em_varredura_ampla(repo):
    """Varre muitas perguntas; nenhum template pode produzir número sem origem."""
    agente = Agente(repo=repo, modo="offline")
    perguntas = [
        "ranking de vendas por m²", "qual a média de fluxo?",
        "menor aluguel por m²", "efeito de março", "efeito de novembro",
        "projete o ano todo", "projete dezembro para Moda Viva",
        "e se o fluxo cair 20%?", "e se o fluxo subir 5% em julho?",
        "quais são suas limitações?", "aluguel percentual da Livraria Horizonte",
        "vendas por visitante em setembro", "maior fluxo em dezembro",
    ]
    falhas = []
    for p in perguntas:
        t = agente.responder(p)
        if not t.veredito.ok:
            falhas.append((p, [o.texto for o in t.veredito.orfaos]))
    assert not falhas, f"órfãos em: {falhas}"


# --------------------------------------------------------------------------- #
# caminho online, com LLM falso
# --------------------------------------------------------------------------- #
class LLMFalso:
    """Devolve respostas roteirizadas, contando as chamadas."""

    def __init__(self, respostas: list[RespostaLLM]) -> None:
        self.respostas = list(respostas)
        self.mensagens_recebidas: list[list[dict]] = []

        class _Cfg:
            descricao = "falso:teste"

        self.config = _Cfg()

    def conversar(self, mensagens, ferramentas):
        self.mensagens_recebidas.append(list(mensagens))
        return self.respostas.pop(0)


def test_online_executa_ferramenta_e_devolve_texto(repo):
    cliente = LLMFalso([
        RespostaLLM(chamadas=[ChamadaFerramenta("c1", "event_effect", {"mes": 12})]),
        # 1,435 é o multiplicador que a FIXTURE devolve. Estava 1,3649 aqui — o valor
        # medido sobre a base real, que a fixture não reproduz. O teste passava mesmo
        # assim por causa de um furo na regex do guardrail: "1,3649x" era truncado para
        # "1", e a tolerância de um inteiro é ±0,5, então o 1 casava com 1,435. Um número
        # inventado passava pelo verificador. Ver CONTRATO-ISSUES #24.
        RespostaLLM(texto="Dezembro roda a 1,435x a média anual."),
    ])
    agente = Agente(repo=repo, modo="online", cliente=cliente)
    turno = agente.responder("Qual o efeito de dezembro?")
    assert turno.modo == "online"
    assert turno.ferramentas_usadas == ["event_effect"]
    assert turno.veredito.ok
    assert turno.tentativas == 1, "a resposta certa não pode precisar de refação"


def test_online_guardrail_manda_refazer(repo):
    """Primeira resposta inventa um número; a segunda corrige."""
    cliente = LLMFalso([
        RespostaLLM(chamadas=[ChamadaFerramenta("c1", "event_effect", {"mes": 12})]),
        RespostaLLM(texto="O Natal sozinho vale 41,3% do ano."),
        RespostaLLM(texto="Dezembro roda a 1,435x a média anual, com o evento Natal."),
    ])
    agente = Agente(repo=repo, modo="online", cliente=cliente)
    turno = agente.responder("Qual o efeito de dezembro?")
    assert turno.tentativas == 2
    assert turno.veredito.ok
    correcao = cliente.mensagens_recebidas[-1][-1]["content"]
    assert "BLOQUEADO" in correcao and "41,3" in correcao


def test_online_degrada_apos_duas_falhas(repo):
    cliente = LLMFalso([
        RespostaLLM(chamadas=[ChamadaFerramenta("c1", "event_effect", {"mes": 12})]),
        RespostaLLM(texto="Vale 41,3% do ano."),
        RespostaLLM(texto="Na verdade vale 52,7% do ano."),
    ])
    agente = Agente(repo=repo, modo="online", cliente=cliente)
    turno = agente.responder("Qual o efeito de dezembro?")
    assert not turno.veredito.ok
    assert "não responder a arriscar" in turno.resposta


def test_rodar_violacao_offline_bloqueio_final_e_sucesso(agente, capsys):
    """Caminho offline: a violação é barrada na saída — veredito BLOQUEADO, rc 0."""
    from src.agent.cli import rodar_violacao

    assert rodar_violacao(agente, traco=False) == 0
    assert "O guardrail pegou" in capsys.readouterr().out


def test_rodar_violacao_online_intervencao_e_sucesso(repo, capsys):
    """O caminho do palco (era o bug E-2): a violação plantada é bloqueada, o
    modelo refaz, a refeita vem limpa e é aprovada. O sistema funcionou —
    o harness tem que dizer sucesso (rc 0), não 'FALHA: isso é um bug'."""
    from src.agent.cli import rodar_violacao

    cliente = LLMFalso([
        RespostaLLM(chamadas=[ChamadaFerramenta("c1", "event_effect", {"mes": 12})]),
        RespostaLLM(texto="Dezembro concentra o pico do ano; o ganho vem de fluxo."),
        RespostaLLM(texto="Refeito: o pico é em dezembro e o ganho vem de fluxo."),
    ])
    agente = Agente(repo=repo, modo="online", cliente=cliente)
    assert rodar_violacao(agente, traco=False) == 0
    saida = capsys.readouterr().out
    assert "O guardrail pegou" in saida
    assert "2.847,55" in saida            # o órfão barrado aparece como evidência
    assert "FALHA" not in saida


def test_rodar_violacao_sem_intervencao_e_falha(repo, capsys):
    """Se a violação passar sem o guardrail encostar nela, aí sim é bug: rc 1."""
    from src.agent.cli import rodar_violacao
    from src.agent.contratos import Turno

    class AgenteFurado:
        def responder(self, pergunta, injetar_violacao=False):
            class _V:
                ok = True
                orfaos = []
                mensagem = "nada a conferir"

            return Turno(pergunta, "Passou tudo.", [], "online", _V())

    assert rodar_violacao(AgenteFurado(), traco=False) == 1
    assert "FALHA" in capsys.readouterr().out


def test_online_recusa_carrega_model_card_antes(repo):
    cliente = LLMFalso([RespostaLLM(texto="Não posso responder isso.")])
    agente = Agente(repo=repo, modo="online", cliente=cliente)
    turno = agente.responder("Qual o fluxo total do shopping?")
    assert turno.recusa == "fluxo_total_shopping"
    assert turno.ferramentas_usadas == ["get_model_card"]
    sistemas = [m for m in cliente.mensagens_recebidas[0] if m["role"] == "system"]
    assert any("ALERTA DE ESCOPO" in m["content"] for m in sistemas)


def test_online_sobrevive_a_falha_de_rede(repo):
    class Explode:
        config = type("C", (), {"descricao": "falso:erro"})()

        def conversar(self, mensagens, ferramentas):
            raise RuntimeError("connection reset")

    turno = Agente(repo=repo, modo="online", cliente=Explode()).responder("oi")
    assert turno.erro and "connection reset" in turno.resposta


def test_online_ferramenta_inexistente_vira_payload_de_erro(repo):
    cliente = LLMFalso([
        RespostaLLM(chamadas=[ChamadaFerramenta("c1", "run_sql", {"q": "select 1"})]),
        RespostaLLM(texto="Não tenho essa ferramenta."),
    ])
    agente = Agente(repo=repo, modo="online", cliente=cliente)
    turno = agente.responder("rode um SQL")
    assert turno.passos[0].houve_erro
    assert turno.veredito.ok


# --------------------------------------------------------------------------- #
# roteador offline
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("pergunta,intent", [
    ("qual loja vendeu mais em dezembro?", "descritiva"),
    ("projete as vendas de janeiro do ano que vem", "projecao"),
    ("e se uma campanha aumentar o fluxo em 15% em março?", "cenario"),
    ("qual o efeito do Natal?", "evento"),
    ("quais são suas limitações?", "model_card"),
])
def test_classificacao_de_intencao(pergunta, intent):
    assert offline.classificar(pergunta) == intent


@pytest.mark.parametrize("texto,esperado", [
    ("aumentar o fluxo em 15%", 15.0),
    ("subir 7,5%", 7.5),
    ("uma queda de 20% no fluxo", -20.0),
])
def test_extracao_de_percentual(texto, esperado):
    assert offline.extrair_pct(texto) == esperado


def test_formatacao_ptbr():
    assert offline.fmt(1422.38) == "1.422,38"
    assert offline.fmt(-17.1, 1) == "-17,1"
    assert offline.pct(34.9, 1, sinal=True) == "+34,9%"


def test_traco_e_serializavel(agente):
    """O painel da demo precisa serializar o traço."""
    turno = agente.responder("qual loja vendeu mais em dezembro?")
    json.dumps(turno.traco(), ensure_ascii=False)


# --------------------------------------------------------------------------- #
# contra os artefatos reais da CH-1/CH-2, quando existirem
# --------------------------------------------------------------------------- #
def _repo_producao() -> Repositorio | None:
    """Repositório de produção, ou None se a CH-1/CH-2 ainda não entregaram."""
    try:
        r = Repositorio()
        r.fato
    except Exception:
        return None
    return None if r.procedencia.usando_fixture else r


producao = pytest.mark.skipif(
    _repo_producao() is None,
    reason="data/processed e reports/ ainda não têm os artefatos da CH-1/CH-2")


def _repo_empregador() -> Repositorio | None:
    """Produção, mas só quando os artefatos vieram da base do empregador.

    `producao` acima pergunta apenas "os artefatos existem?". Isso basta para as
    checagens estruturais, e não basta para um teste que afirma um número medido
    sobre a base do empregador: num clone limpo o pipeline constrói
    data/processed/ a partir do substituto sintético, que reproduz a estrutura do
    problema e nunca os valores. O rótulo em data/processed/_fonte.json é o que
    separa os dois casos.
    """
    r = _repo_producao()
    if r is None:
        return None
    try:
        from src.pipeline.provenance import read_provenance

        rotulo = read_provenance().get("rotulo")
    except Exception:
        return None
    return r if rotulo == "empregador" else None


dados_do_empregador = pytest.mark.skipif(
    _repo_empregador() is None,
    reason="data/processed/ não veio da base do empregador — ver o rótulo em "
           "data/processed/_fonte.json. Os 'Fatos medidos' do CONTRATO são "
           "medidas do dado real; sobre o sintético eles divergem por construção.")


@producao
@pytest.mark.parametrize("rotulo,pergunta", ROTEIRO, ids=[r for r, _ in ROTEIRO])
def test_roteiro_contra_dados_reais(rotulo, pergunta):
    """O roteiro ensaiado tem que passar no guardrail com os dados de verdade."""
    turno = Agente(repo=_repo_producao(), modo="offline").responder(pergunta)
    assert turno.veredito.ok, (
        f"[{rotulo}] órfãos: {[o.texto for o in turno.veredito.orfaos]}\n{turno.resposta}")


@producao
def test_artefatos_reais_respeitam_o_contrato():
    """Os campos que as ferramentas leem existem nos JSONs da CH-2."""
    r = _repo_producao()
    assert len(r.fato) == 120 and not r.avisos_integridade
    assert set(r.modelo_sazonal["multiplicadores_mes"]) == {str(m) for m in range(1, 13)}
    assert r.modelo_sazonal["residuo_sigma"] > 0
    assert 0 < r.modelo_elasticidade["elasticidade"] < 2
    assert len(r.modelo_elasticidade["ic95"]) == 2
    assert r.pca["agrupado"]["cargas_pc1"]
    assert r.model_card["nao_pode_afirmar"]


@dados_do_empregador
def test_dezembro_e_o_pico_nos_dados_reais():
    """Fato do CONTRATO: Dezembro +34.9%, Março o vale."""
    r = _repo_empregador()
    from src.agent import tools

    dez = tools.executar(r, "event_effect", {"mes": 12})["resultado"]
    mar = tools.executar(r, "event_effect", {"mes": 3})["resultado"]
    assert dez["observado"]["variacao_vendas_pct_vs_media_anual"] == pytest.approx(34.9, abs=1.0)
    assert mar["observado"]["variacao_vendas_pct_vs_media_anual"] == pytest.approx(-17.1, abs=1.0)


# --------------------------------------------------------------------------- #
# Chave inválida degradava PIOR que chave ausente — CONTRATO-ISSUES #25
# --------------------------------------------------------------------------- #

class LLMQueRecusaCredencial:
    """Simula a chave que só se revela inválida no primeiro POST."""

    def __init__(self):
        self.chamadas = 0

    def conversar(self, *a, **k):
        self.chamadas += 1
        raise SemCredencial(
            "anthropic:claude-haiku-4-5 recusou a credencial (HTTP 401). "
            "O agente segue no modo offline (ferramentas determinísticas, sem LLM).")


def test_chave_invalida_degrada_para_offline_e_responde(repo):
    """O estado do achado 4: com chave ausente o agente cai para offline com mensagem
    clara; com chave inválida ele ia online, tomava 401 e imprimia o corpo do erro."""
    cliente = LLMQueRecusaCredencial()
    agente = Agente(repo=repo, modo="online", cliente=cliente)
    turno = agente.responder("Qual loja teve a maior venda por m² em dezembro?")

    assert agente.modo == "offline", "a chave recusada tem de degradar o agente"
    assert agente.aviso_modo and "401" in agente.aviso_modo
    assert turno.veredito.ok, [o.texto for o in turno.veredito.orfaos]
    assert turno.resposta.strip() and "Falha ao falar com o modelo" not in turno.resposta


def test_chave_invalida_nao_produz_orfao_falso(repo):
    """O sintoma que lia como o guardrail quebrando: os dígitos da mensagem de erro
    ('4', '5', '401') viravam órfãos."""
    agente = Agente(repo=repo, modo="online", cliente=LLMQueRecusaCredencial())
    turno = agente.responder("Qual o efeito de dezembro?")
    assert turno.veredito.orfaos == [], [o.texto for o in turno.veredito.orfaos]


def test_nao_insiste_na_chave_recusada_no_turno_seguinte(repo):
    """Uma chave inválida não readquire validade — insistir custa uma ida à rede por
    turno e repete a mensagem assustadora."""
    cliente = LLMQueRecusaCredencial()
    agente = Agente(repo=repo, modo="online", cliente=cliente)
    agente.responder("Qual o efeito de dezembro?")
    agente.responder("E em março?")
    assert cliente.chamadas == 1


def test_erro_de_transporte_nao_vira_orfao(repo):
    """Classe maior que o 401: QUALQUER mensagem de erro com dígito virava órfão.
    Mensagem de transporte não é afirmação sobre os dados — não há o que conferir."""
    class LLMQueQuebra:
        def conversar(self, *a, **k):
            raise RuntimeError("timeout de 30s após 3 tentativas")

    agente = Agente(repo=repo, modo="online", cliente=LLMQueQuebra())
    turno = agente.responder("Qual o efeito de dezembro?")

    assert turno.erro
    assert turno.veredito.ok, "erro de transporte não pode ser reprovado como alucinação"
    assert turno.veredito.orfaos == []
