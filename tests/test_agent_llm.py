"""Testes do cliente LLM: detecção de provedor e o dialeto do Ollama.

Nenhum teste aqui fala com a rede — o transporte é dublado. O que se testa é a
tradução entre o formato interno de mensagem e cada dialeto, que é onde mora o
erro silencioso.
"""

from __future__ import annotations

import json

import pytest

from src.agent import llm
from src.agent.llm import ChamadaFerramenta, ClienteLLM, Config, SemCredencial


@pytest.fixture(autouse=True)
def ambiente_limpo(monkeypatch):
    for v in ["LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL",
              "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OFL_LLM", "OFL_TOOL_CALLING"]:
        monkeypatch.delenv(v, raising=False)


# --------------------------------------------------------------------------- #
# detecção de provedor
# --------------------------------------------------------------------------- #
def test_sem_chave_cai_no_ollama(monkeypatch):
    """O padrão de fábrica: sem credencial nenhuma, usa o modelo local."""
    monkeypatch.setattr(llm, "ollama_no_ar", lambda *a, **k: True)
    cfg = llm.detectar_config()
    assert cfg.provedor == "ollama"
    assert cfg.modelo == "llama3.1:latest"
    assert cfg.base_url == "http://localhost:11434"


def test_ollama_fora_do_ar_e_sem_chave_nao_ha_online(monkeypatch):
    monkeypatch.setattr(llm, "ollama_no_ar", lambda *a, **k: False)
    with pytest.raises(SemCredencial, match="Ollama"):
        llm.detectar_config()
    assert llm.disponivel() is False


def test_chave_de_api_tem_precedencia_sobre_o_local(monkeypatch):
    monkeypatch.setattr(llm, "ollama_no_ar", lambda *a, **k: True)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-teste")
    assert llm.detectar_config().provedor == "anthropic"


def test_provedor_explicito_sem_chave_falha(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(SemCredencial):
        llm.detectar_config()


def test_provedor_desconhecido(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "inventado")
    with pytest.raises(SemCredencial, match="desconhecido"):
        llm.detectar_config()


def test_modelo_e_url_configuraveis(monkeypatch):
    monkeypatch.setattr(llm, "ollama_no_ar", lambda *a, **k: True)
    monkeypatch.setenv("LLM_MODEL", "qwen2.5:3b")
    monkeypatch.setenv("LLM_BASE_URL", "http://outro:1234")
    cfg = llm.detectar_config()
    assert cfg.modelo == "qwen2.5:3b" and cfg.base_url == "http://outro:1234"


# --------------------------------------------------------------------------- #
# dialeto nativo do Ollama (válvula de escape, OFL_TOOL_CALLING=nativo)
# --------------------------------------------------------------------------- #
def _cliente(monkeypatch, resposta: dict,
             tool_calling: str = "nativo") -> tuple[ClienteLLM, dict]:
    capturado: dict = {}
    cfg = Config("ollama", "llama3.1:latest", "http://localhost:11434", "nao-usada",
                 tool_calling=tool_calling)
    cli = ClienteLLM(cfg)

    def falso_post(url, headers, corpo):
        capturado["url"] = url
        capturado["corpo"] = corpo
        return resposta

    monkeypatch.setattr(cli, "_post", falso_post)
    return cli, capturado


def test_ollama_le_chamada_de_ferramenta(monkeypatch):
    cli, cap = _cliente(monkeypatch, {"message": {
        "content": "",
        "tool_calls": [{"function": {"name": "event_effect", "arguments": {"mes": 12}}}]}})
    r = cli.conversar([{"role": "user", "content": "oi"}], [])
    assert r.quer_ferramenta
    assert r.chamadas[0].nome == "event_effect"
    assert r.chamadas[0].argumentos == {"mes": 12}
    assert r.chamadas[0].id, "o laço do agente precisa de um id; o Ollama não manda"
    assert cap["url"].endswith("/api/chat")
    assert cap["corpo"]["stream"] is False


def test_ollama_aceita_argumentos_como_string_json(monkeypatch):
    """Algumas versões devolvem `arguments` serializado."""
    cli, _ = _cliente(monkeypatch, {"message": {
        "tool_calls": [{"function": {"name": "query_data",
                                     "arguments": json.dumps({"metrica": "vendas_m2"})}}]}})
    r = cli.conversar([{"role": "user", "content": "oi"}], [])
    assert r.chamadas[0].argumentos == {"metrica": "vendas_m2"}


def test_ollama_argumentos_corrompidos_nao_explodem(monkeypatch):
    cli, _ = _cliente(monkeypatch, {"message": {
        "tool_calls": [{"function": {"name": "query_data", "arguments": "{nao é json"}}]}})
    assert cli.conversar([{"role": "user", "content": "oi"}], []).chamadas[0].argumentos == {}


def test_ollama_texto_simples(monkeypatch):
    cli, _ = _cliente(monkeypatch, {"message": {"content": "resposta final"}})
    r = cli.conversar([{"role": "user", "content": "oi"}], [])
    assert r.texto == "resposta final" and not r.quer_ferramenta


def test_ollama_serializa_historico_de_ferramenta(monkeypatch):
    """A ida e volta assistant(tool_calls) -> tool(resultado) tem de sobreviver."""
    cli, cap = _cliente(monkeypatch, {"message": {"content": "ok"}})
    cli.conversar([
        {"role": "system", "content": "regras"},
        {"role": "user", "content": "qual o efeito de dezembro?"},
        {"role": "assistant", "content": "",
         "tool_calls": [ChamadaFerramenta("id1", "event_effect", {"mes": 12})]},
        {"role": "tool", "tool_call_id": "id1", "name": "event_effect",
         "content": '{"resultado": 1}'},
    ], [{"name": "event_effect", "description": "d", "parameters": {}}])

    papeis = [m["role"] for m in cap["corpo"]["messages"]]
    assert papeis == ["system", "user", "assistant", "tool"]
    assert cap["corpo"]["messages"][2]["tool_calls"][0]["function"]["name"] == "event_effect"
    assert cap["corpo"]["tools"][0]["function"]["name"] == "event_effect"


def test_erro_http_vira_excecao_com_contexto(monkeypatch):
    cfg = Config("ollama", "llama3.1:latest", "http://localhost:11434", "x")
    cli = ClienteLLM(cfg)

    class Resp:
        status_code = 500
        text = "boom"

    monkeypatch.setattr(llm.httpx, "Client", lambda **k: type(
        "C", (), {"__enter__": lambda s: type("I", (), {"post": lambda *a, **kw: Resp()})(),
                  "__exit__": lambda *a: False})())
    with pytest.raises(RuntimeError, match="ollama:llama3.1"):
        cli.conversar([{"role": "user", "content": "oi"}], [])


# --------------------------------------------------------------------------- #
# tool calling por gramática (padrão do backend Ollama)
# --------------------------------------------------------------------------- #
FERRAMENTAS = [{
    "name": "event_effect",
    "description": "efeito do mês",
    "parameters": {"type": "object",
                   "properties": {"mes": {"type": "integer", "minimum": 1,
                                          "maximum": 12}},
                   "required": ["mes"]},
}]


def test_esquema_de_decisao_forca_forma():
    """Um ramo por ferramenta (nome em const) + o ramo 'responder'."""
    esq = llm.esquema_de_decisao(FERRAMENTAS)
    ramos = esq["oneOf"]
    assert len(ramos) == 2
    assert ramos[0]["properties"]["ferramenta"]["const"] == "event_effect"
    assert ramos[0]["properties"]["argumentos"] == FERRAMENTAS[0]["parameters"]
    assert ramos[-1]["properties"]["acao"]["const"] == "responder"
    # sem ferramentas, só a forma 'responder' é amostrável
    assert llm.esquema_de_decisao([])["properties"]["acao"]["const"] == "responder"


def test_gramatica_envia_format_e_nao_tools(monkeypatch):
    cli, cap = _cliente(monkeypatch, {"message": {"content": json.dumps(
        {"acao": "responder", "resposta": "ok"})}}, tool_calling="gramatica")
    r = cli.conversar([{"role": "system", "content": "regras"},
                       {"role": "user", "content": "oi"}], FERRAMENTAS)
    assert r.texto == "ok" and not r.quer_ferramenta
    assert "tools" not in cap["corpo"], "a gramática substitui o tool calling nativo"
    assert cap["corpo"]["format"] == llm.esquema_de_decisao(FERRAMENTAS)
    # o protocolo entra como system depois das regras, antes da conversa
    papeis = [m["role"] for m in cap["corpo"]["messages"]]
    assert papeis == ["system", "system", "user"]
    assert "PROTOCOLO" in cap["corpo"]["messages"][1]["content"]


def test_gramatica_le_chamada_de_ferramenta(monkeypatch):
    cli, _ = _cliente(monkeypatch, {"message": {"content": json.dumps(
        {"acao": "chamar_ferramenta", "ferramenta": "event_effect",
         "argumentos": {"mes": 12}})}}, tool_calling="gramatica")
    r = cli.conversar([{"role": "user", "content": "efeito de dezembro?"}], FERRAMENTAS)
    assert r.quer_ferramenta
    assert r.chamadas[0].nome == "event_effect"
    assert r.chamadas[0].argumentos == {"mes": 12}
    assert r.chamadas[0].id, "o laço do agente precisa de um id"


def test_gramatica_serializa_historico_de_ferramenta(monkeypatch):
    """A ida e volta vira JSON de decisão + RESULTADO em texto, sem role tool."""
    cli, cap = _cliente(monkeypatch, {"message": {"content": json.dumps(
        {"acao": "responder", "resposta": "feito"})}}, tool_calling="gramatica")
    cli.conversar([
        {"role": "user", "content": "qual o efeito de dezembro?"},
        {"role": "assistant", "content": "",
         "tool_calls": [ChamadaFerramenta("id1", "event_effect", {"mes": 12})]},
        {"role": "tool", "tool_call_id": "id1", "name": "event_effect",
         "content": '{"resultado": 1}'},
    ], FERRAMENTAS)
    msgs = cap["corpo"]["messages"]
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "user"]
    assert json.loads(msgs[2]["content"])["ferramenta"] == "event_effect"
    assert msgs[3]["content"].startswith("RESULTADO da ferramenta event_effect:")


def test_gramatica_degrada_para_texto_se_backend_ignorar_format(monkeypatch):
    cli, _ = _cliente(monkeypatch, {"message": {"content": "texto solto"}},
                      tool_calling="gramatica")
    r = cli.conversar([{"role": "user", "content": "oi"}], FERRAMENTAS)
    assert r.texto == "texto solto" and not r.quer_ferramenta


# --------------------------------------------------------------------------- #
# switch de backend OFL_LLM + strict tool use no caminho anthropic
# --------------------------------------------------------------------------- #
def test_ofl_llm_anthropic_usa_haiku(monkeypatch):
    monkeypatch.setenv("OFL_LLM", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-teste")
    cfg = llm.detectar_config()
    assert cfg.provedor == "anthropic"
    assert cfg.modelo == "claude-haiku-4-5"


def test_ofl_llm_anthropic_sem_chave_tem_mensagem_clara(monkeypatch):
    monkeypatch.setenv("OFL_LLM", "anthropic")
    with pytest.raises(SemCredencial, match="modo offline"):
        llm.detectar_config()


def test_ofl_llm_tem_precedencia_sobre_llm_provider(monkeypatch):
    monkeypatch.setattr(llm, "ollama_no_ar", lambda *a, **k: True)
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("OFL_LLM", "ollama")
    assert llm.detectar_config().provedor == "ollama"


def test_agente_degrada_para_offline_com_aviso(monkeypatch):
    """OFL_LLM=anthropic sem chave: nunca estoura; degrada e explica."""
    from src.agent.agent import Agente
    from src.agent.loader import Repositorio

    monkeypatch.setenv("OFL_LLM", "anthropic")
    agente = Agente(repo=Repositorio(forcar_fixture=True), modo="auto")
    assert agente.modo == "offline"
    assert agente.aviso_modo and "modo offline" in agente.aviso_modo


def test_anthropic_manda_strict_e_esquema_limpo(monkeypatch):
    capturado: dict = {}
    cfg = Config("anthropic", "claude-haiku-4-5", "https://api.anthropic.com", "sk-x")
    cli = ClienteLLM(cfg)

    def falso_post(url, headers, corpo):
        capturado["url"] = url
        capturado["corpo"] = corpo
        return {"content": [{"type": "text", "text": "ok"}]}

    monkeypatch.setattr(cli, "_post", falso_post)
    cli.conversar([{"role": "user", "content": "oi"}], FERRAMENTAS)
    tool = capturado["corpo"]["tools"][0]
    assert tool["strict"] is True
    assert tool["input_schema"]["additionalProperties"] is False
    # minimum/maximum não são aceitos pelo strict e saem do schema
    assert "minimum" not in tool["input_schema"]["properties"]["mes"]
    assert capturado["url"].endswith("/v1/messages")


def test_esquema_estrito_preserva_required_e_enum():
    limpo = llm.esquema_estrito({
        "type": "object",
        "properties": {"metrica": {"type": "string", "enum": ["a", "b"]},
                       "mes": {"type": "integer", "minimum": 1, "maximum": 12}},
        "required": ["metrica"],
    })
    assert limpo["required"] == ["metrica"]
    assert limpo["properties"]["metrica"]["enum"] == ["a", "b"]
    assert limpo["additionalProperties"] is False
