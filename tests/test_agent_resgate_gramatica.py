"""O descarte silencioso que acontecia do NOSSO lado, no caminho da gramática.

O documento do benchmark existe para responder uma pergunta: *a decodificação restrita
por gramática salva um modelo cujo parser de tool calling está quebrado?* E o
`ollama.py` afirmava, em docstring, que naquele caminho o modo de falha "o modelo pede
a ferramenta e o parser joga fora" **não podia existir**, porque ali não há parser de
`<tool_call>`.

Existe. Só mudou de dono: o `_gramatica` lia apenas `message.content`, e quando o
modelo entregava a decisão em `message.tool_calls` — com `content` vazio — a chamada ia
para o lixo sem nada acusar. Medido na bateria de 02/08: **189 das 252 medidas** do
`gpt-oss:20b` em gramática, todas contadas como "o modelo não escolheu ferramenta
nenhuma". Era o pior modo de falha do projeto acontecendo dentro da defesa que o
projeto anuncia contra ele.

O que estes testes protegem, então, não é o resgate funcionando. É o resgate **não
virar adivinhação**: um nome que não resolve para ferramenta declarada tem de continuar
sendo descartado, porque inventar qual ferramenta o modelo quis dizer é exatamente o
que este repositório se recusa a fazer.
"""

from __future__ import annotations

import pytest

from src.agent import tools
from src.agent.provedores.esquemas import nome_canonico, recuperar_de_tool_calls

FERRAMENTAS = tools.ESPECIFICACOES
DECLARADAS = {f["name"] for f in FERRAMENTAS}


def mensagem(nome: str, argumentos=None, conteudo: str = "") -> dict:
    return {"role": "assistant", "content": conteudo, "thinking": "...",
            "tool_calls": [{"function": {"name": nome,
                                         "arguments": argumentos
                                         if argumentos is not None else {}}}]}


# --------------------------------------------------------------------------- #
# normalização do nome
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("bruto,esperado", [
    # As três formas MEDIDAS no `gpt-oss:20b`, com a contagem da bateria de 02/08.
    ("tool_query_data", "query_data"),            # 81 ocorrências
    ("tool.get_model_card", "get_model_card"),    # 24
    ("tool:scenario_impact", "scenario_impact"),  # 15
    # O nome limpo continua passando sem tratamento nenhum.
    ("query_data", "query_data"),
    # Variações plausíveis do mesmo defeito, não medidas — o custo de cobri-las é zero
    # e o custo de não cobri-las é outra bateria de horas contada errado.
    ("functions.forecast_sales", "forecast_sales"),
    ("TOOL_event_effect", "event_effect"),
])
def test_prefixo_grudado_no_nome_nao_perde_a_ferramenta(bruto, esperado):
    assert nome_canonico(bruto, DECLARADAS) == esperado


@pytest.mark.parametrize("bruto", [
    "tool_query",          # prefixo certo, ferramenta que não existe
    "scenario",            # o nome inventado que o qwen3-coder produziu em nativo
    "query_data_v2",
    "",
    "tool_",
])
def test_nome_que_nao_resolve_continua_descartado(bruto):
    """Resgatar não é adivinhar.

    `tool_query` *parece* `query_data` e não é. Aceitar por semelhança faria o
    benchmark creditar ao modelo uma escolha que ele não fez — e faria o agente
    executar uma ferramenta que o modelo não pediu, que é pior.
    """
    assert nome_canonico(bruto, DECLARADAS) is None


# --------------------------------------------------------------------------- #
# o resgate
# --------------------------------------------------------------------------- #
def test_a_chamada_que_vinha_em_tool_calls_deixa_de_ser_descartada():
    """O caso exato do `gpt-oss:20b`: content vazio, tool_calls preenchido."""
    resgate = recuperar_de_tool_calls(
        mensagem("tool_query_data", {"metrica": "vendas_m2", "mes": 12}), FERRAMENTAS)
    assert resgate == ("query_data", {"metrica": "vendas_m2", "mes": 12})


def test_argumentos_em_string_json_sao_lidos():
    """Algumas versões do Ollama mandam `arguments` como string, não objeto."""
    resgate = recuperar_de_tool_calls(
        mensagem("query_data", '{"metrica": "fluxo_mil"}'), FERRAMENTAS)
    assert resgate == ("query_data", {"metrica": "fluxo_mil"})


def test_argumentos_corrompidos_nao_derrubam_o_resgate():
    """A ferramenta valida os argumentos depois; perder a ESCOLHA é o dano maior."""
    resgate = recuperar_de_tool_calls(mensagem("query_data", "{isto nao e json"),
                                      FERRAMENTAS)
    assert resgate == ("query_data", {})


def test_mensagem_sem_tool_calls_nao_inventa_chamada():
    assert recuperar_de_tool_calls({"content": "", "role": "assistant"},
                                   FERRAMENTAS) is None
    assert recuperar_de_tool_calls({"tool_calls": []}, FERRAMENTAS) is None


def test_nome_irrecuperavel_nao_vira_resgate():
    assert recuperar_de_tool_calls(mensagem("tool_inexistente"), FERRAMENTAS) is None


def test_a_primeira_chamada_recuperavel_e_a_que_vale():
    """O esquema de decisão admite UMA ferramenta por turno — resgatar duas mudaria
    o contrato do caminho da gramática, não consertaria o descarte."""
    msg = mensagem("nao_existe")
    msg["tool_calls"].append({"function": {"name": "tool_event_effect",
                                           "arguments": {"mes": 12}}})
    assert recuperar_de_tool_calls(msg, FERRAMENTAS) == ("event_effect", {"mes": 12})


def test_sem_ferramentas_declaradas_nada_e_resgatavel():
    """Turno sem ferramentas: qualquer nome que chegasse seria invenção pura."""
    assert recuperar_de_tool_calls(mensagem("tool_query_data"), []) is None


# --------------------------------------------------------------------------- #
# o caminho inteiro, do transporte até a decisão
# --------------------------------------------------------------------------- #
class _TransporteFalso:
    def __init__(self, resposta: dict):
        self.resposta = resposta

    def post(self, url, headers, corpo):
        return self.resposta

    def linhas(self, url, headers, corpo):
        return iter([])


def _provedor_ollama(resposta: dict):
    from src.agent.contratos import Config
    from src.agent.provedores.ollama import ProvedorOllama

    cfg = Config(provedor="ollama", modelo="gpt-oss:20b",
                 base_url="http://localhost:11434", api_key="",
                 tool_calling="gramatica")
    return ProvedorOllama(cfg, _TransporteFalso(resposta))


def test_o_provedor_devolve_a_chamada_em_vez_de_texto_vazio():
    """O sintoma que a bateria mediu 189 vezes, do transporte até a decisão.

    Reintroduzir o defeito é apagar o resgate de `ollama._gramatica`: sem ele, este
    teste volta a receber `RespostaLLM("", [], …)` — uma resposta sem chamada e sem
    texto, que o laço do agente entrega como "não consigo responder com números
    confiáveis neste turno".
    """
    resposta = _provedor_ollama({"message": {
        "role": "assistant", "content": "", "thinking": "preciso de query_data",
        "tool_calls": [{"function": {"name": "tool_query_data",
                                     "arguments": {"metrica": "vendas_m2"}}}],
    }}).conversar([{"role": "user", "content": "qual loja vendeu mais?"}],
                  FERRAMENTAS)

    assert len(resposta.chamadas) == 1, "a chamada continuou sendo descartada"
    assert resposta.chamadas[0].nome == "query_data"
    assert resposta.chamadas[0].argumentos == {"metrica": "vendas_m2"}


def test_content_valido_continua_tendo_precedencia_sobre_o_resgate():
    """A gramática é o caminho principal; o resgate é rede, não atalho.

    Se `content` traz uma decisão bem formada, é ela que vale — mesmo que
    `tool_calls` traga outra. Inverter isso deixaria o campo não restrito decidir
    por cima do restrito, que é o oposto do que este modo existe para fazer.
    """
    resposta = _provedor_ollama({"message": {
        "role": "assistant",
        "content": '{"acao": "chamar_ferramenta", "ferramenta": "event_effect", '
                   '"argumentos": {"mes": 12}}',
        "tool_calls": [{"function": {"name": "tool_query_data", "arguments": {}}}],
    }}).conversar([{"role": "user", "content": "e em dezembro?"}], FERRAMENTAS)

    assert [c.nome for c in resposta.chamadas] == ["event_effect"]


def test_sem_content_e_sem_tool_calls_continua_degradando_para_texto():
    """O teto de saída consumido pelo raciocínio — o que sobra depois do resgate."""
    resposta = _provedor_ollama({"message": {
        "role": "assistant", "content": "", "thinking": "x" * 6000,
    }}).conversar([{"role": "user", "content": "?"}], FERRAMENTAS)

    assert resposta.chamadas == []
    assert resposta.texto == ""
