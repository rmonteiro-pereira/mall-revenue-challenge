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
    assert cfg.modelo == "qwen3.5:9b"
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
    # `argumentos` sai FECHADO: era o schema da ferramenta cru, e aí a gramática
    # restringia qual ferramenta e não o que ia dentro dela (CONTRATO-ISSUES #26).
    assert ramos[0]["properties"]["argumentos"] == {
        **FERRAMENTAS[0]["parameters"], "additionalProperties": False}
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


# --------------------------------------------------------------------------- #
# Chave INVÁLIDA tem de degradar pelo mesmo caminho que chave AUSENTE
#
# O achado (CONTRATO-ISSUES #25): `detectar_config()` confere PRESENÇA de chave, não
# validade. Com uma chave inválida o agente ia online, tomava 401 e imprimia o corpo do
# erro; e o guardrail, rodando sobre esse texto, acusava órfãos que eram os dígitos da
# própria mensagem — "✗ guardrail BLOQUEOU … órfãos: ['4','5','401']". Ao vivo, lê como
# o guardrail quebrando.
# --------------------------------------------------------------------------- #

class _RespostaHTTP:
    def __init__(self, status, texto='{"type":"error","error":{"message":"invalid x-api-key"}}'):
        self.status_code, self.text = status, texto

    def json(self):
        return {}


def _fingir_http(monkeypatch, status):
    """Faz todo POST do cliente devolver `status`, sem tocar a rede."""
    class ClientFake:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, *a, **k): return _RespostaHTTP(status)
    monkeypatch.setattr(llm.httpx, "Client", ClientFake)


@pytest.mark.parametrize("status", [401, 403])
def test_credencial_recusada_vira_semcredencial(monkeypatch, status):
    """401/403 é literalmente o que SemCredencial significa: a credencial não serve."""
    _fingir_http(monkeypatch, status)
    cfg = llm.Config(provedor="anthropic", modelo="claude-haiku-4-5",
                     base_url="https://api.anthropic.com", api_key="sk-invalida")
    cliente = llm.ClienteLLM(cfg)
    with pytest.raises(SemCredencial, match="modo offline"):
        cliente.conversar([{"role": "user", "content": "oi"}], [])


def test_mensagem_de_401_nao_vaza_o_corpo_da_resposta(monkeypatch):
    """O corpo é de onde saíam os dígitos que viravam órfãos falsos — e ele pode
    carregar fragmento de chave. Não entra na mensagem."""
    _fingir_http(monkeypatch, 401)
    cfg = llm.Config(provedor="anthropic", modelo="claude-haiku-4-5",
                     base_url="https://api.anthropic.com", api_key="sk-invalida")
    with pytest.raises(SemCredencial) as exc:
        llm.ClienteLLM(cfg).conversar([{"role": "user", "content": "oi"}], [])
    assert "invalid x-api-key" not in str(exc.value)
    assert "sk-invalida" not in str(exc.value)


def test_erro_que_nao_e_de_credencial_continua_erro_comum(monkeypatch):
    """500 não é problema de chave: degradar para offline esconderia uma falha real."""
    _fingir_http(monkeypatch, 500)
    cfg = llm.Config(provedor="anthropic", modelo="claude-haiku-4-5",
                     base_url="https://api.anthropic.com", api_key="sk-ok")
    with pytest.raises(RuntimeError) as exc:
        llm.ClienteLLM(cfg).conversar([{"role": "user", "content": "oi"}], [])
    assert not isinstance(exc.value, SemCredencial)


# --------------------------------------------------------------------------- #
# A FORMA DO WIRE do caminho anthropic — CONTRATO-ISSUES #27
#
# O achado 6 do pente fino era uma hipótese: `esquema_estrito` não promove todas as
# propriedades a `required`, e se o strict tool use do /v1/messages exigisse isso (como o
# do OpenAI exige), a PRIMEIRA chamada de ferramenta voltaria 400. A suíte inteira mocka
# `_post`, então a forma do corpo nunca tinha sido conferida contra o contrato publicado.
#
# Estes testes conferem a forma contra o contrato documentado, sem chave e sem rede. Isso
# não substitui uma chamada real — só uma chave prova o servidor — mas fecha a parte que
# era verificável e que ninguém estava verificando.
# --------------------------------------------------------------------------- #

def _corpo_anthropic(monkeypatch, modelo="claude-haiku-4-5"):
    """Captura o corpo JSON que o cliente enviaria, sem tocar a rede."""
    capturado = {}

    def falso_post(self, url, headers, corpo):
        capturado["url"], capturado["headers"], capturado["corpo"] = url, headers, corpo
        return {"content": [{"type": "text", "text": "ok"}]}

    monkeypatch.setattr(llm.ClienteLLM, "_post", falso_post)
    cfg = llm.Config(provedor="anthropic", modelo=modelo,
                     base_url="https://api.anthropic.com", api_key="sk-teste")
    llm.ClienteLLM(cfg).conversar([{"role": "user", "content": "oi"}], FERRAMENTAS)
    return capturado["corpo"]


def test_strict_vai_no_topo_da_ferramenta_e_nao_no_tool_choice(monkeypatch):
    """`strict: true` é campo da definição da ferramenta, ao lado de name/description/
    input_schema — não uma opção de `tool_choice`."""
    corpo = _corpo_anthropic(monkeypatch)
    (ferramenta,) = corpo["tools"]
    assert ferramenta["strict"] is True
    assert set(ferramenta) == {"name", "description", "strict", "input_schema"}
    assert "strict" not in (corpo.get("tool_choice") or {})


def test_input_schema_cumpre_o_contrato_do_strict(monkeypatch):
    """Todo objeto precisa de `additionalProperties: false` E de um campo `required`."""
    corpo = _corpo_anthropic(monkeypatch)
    schema = corpo["tools"][0]["input_schema"]

    faltando = []

    def conferir(no, caminho="input_schema"):
        if isinstance(no, dict):
            if no.get("type") == "object":
                if no.get("additionalProperties") is not False:
                    faltando.append(f"{caminho}: sem additionalProperties=false")
                if "required" not in no:
                    faltando.append(f"{caminho}: sem 'required'")
            for k, v in no.items():
                conferir(v, f"{caminho}.{k}")
        elif isinstance(no, list):
            for i, v in enumerate(no):
                conferir(v, f"{caminho}[{i}]")

    conferir(schema)
    assert not faltando, faltando


def test_required_nao_precisa_listar_todas_as_propriedades(monkeypatch):
    """A hipótese do achado 6, fixada como resolvida.

    O strict do OpenAI exige que `required` liste todas as propriedades; o da Anthropic
    exige apenas que o campo exista. Se este teste um dia falhar porque alguém "consertou"
    promovendo tudo a required, o argumento opcional deixou de ser opcional — e uma
    ferramenta com argumento opcional obrigatório é pior que o problema hipotético."""
    corpo = _corpo_anthropic(monkeypatch)
    schema = corpo["tools"][0]["input_schema"]
    assert "required" in schema
    assert set(schema["required"]) <= set(schema["properties"])


@pytest.mark.parametrize("chave", sorted(llm._SEM_SUPORTE_ESTRITO))
def test_restricao_sem_suporte_e_removida(chave):
    """Cada palavra-chave que o strict não aceita some do schema, em qualquer profundidade."""
    entrada = {"type": "object",
               "properties": {"a": {"type": "array", "items": {"type": "integer", chave: 3}}}}
    saida = llm.esquema_estrito(entrada)
    assert chave not in json.dumps(saida), saida


def test_minimum_e_maximum_somem_do_schema_estrito():
    """As ferramentas declaram `mes` com minimum/maximum 1..12; o strict não aceita, e a
    ferramenta determinística re-valida de qualquer jeito."""
    saida = llm.esquema_estrito(FERRAMENTAS[0]["parameters"])
    assert "minimum" not in json.dumps(saida) and "maximum" not in json.dumps(saida)
    assert saida["properties"]["mes"]["type"] == "integer"


# ----------------------------------------- parâmetros de amostragem por família de modelo

def test_haiku_recebe_temperature(monkeypatch):
    """O modelo padrão desta lane aceita `temperature`, e temperatura 0 é o que dá
    determinismo à demo."""
    corpo = _corpo_anthropic(monkeypatch, modelo="claude-haiku-4-5")
    assert corpo["temperature"] == 0.0


@pytest.mark.parametrize("modelo", [
    "claude-opus-5", "claude-opus-4-8", "claude-opus-4-7",
    "claude-sonnet-5", "claude-fable-5",
])
def test_modelo_novo_nao_recebe_temperature(monkeypatch, modelo):
    """Nos modelos novos os parâmetros de amostragem foram removidos e voltam 400.
    `LLM_MODEL` é variável de ambiente: apontar para um modelo novo quebrava a primeira
    chamada — a mesma classe de falha da hipótese do achado 6, em outro campo."""
    corpo = _corpo_anthropic(monkeypatch, modelo=modelo)
    assert "temperature" not in corpo
    assert "top_p" not in corpo and "top_k" not in corpo


# ------------------------------------------------------- semente: medição vs entrega

def test_seed_ausente_por_padrao(monkeypatch):
    """Quem conversa com o agente não quer a mesma frase para sempre.

    A semente é exigência de MEDIÇÃO, não de comportamento: ausente do ambiente,
    nada é enviado e o padrão de entrega não muda.
    """
    monkeypatch.delenv("LLM_SEED", raising=False)
    assert "seed" not in llm.opcoes_ollama(Config(provedor="ollama", modelo="m", base_url="", api_key=""))


def test_seed_do_ambiente_vai_para_o_ollama(monkeypatch):
    """Sem isto, 'rode este comando e reproduza os números' era promessa vazia.

    Com temperatura 0 a amostragem é gulosa, mas o Ollama semeia o RNG por
    requisição e o desempate entre logits quase iguais muda entre corridas. O
    `bench` fixa a semente por repetição (`base + rep`) justamente para a corrida
    inteira voltar igual sem que as três repetições virem uma só.
    """
    monkeypatch.setenv("LLM_SEED", "7")
    assert llm.opcoes_ollama(Config(provedor="ollama", modelo="m", base_url="", api_key=""))["seed"] == 7
