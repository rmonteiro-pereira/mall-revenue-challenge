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
              "OPENAI_API_KEY", "ANTHROPIC_API_KEY"]:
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
# dialeto do Ollama
# --------------------------------------------------------------------------- #
def _cliente(monkeypatch, resposta: dict) -> tuple[ClienteLLM, dict]:
    capturado: dict = {}
    cfg = Config("ollama", "llama3.1:latest", "http://localhost:11434", "nao-usada")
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
