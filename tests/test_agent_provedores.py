"""O roteador de provedores: resolução, capacidades declaradas e forma do wire.

Nenhum teste aqui fala com a rede — o transporte é dublado. O que se testa é a
tradução entre o formato interno de mensagem e cada dialeto, que é onde mora o erro
silencioso, e a promessa que dá nome ao desenho: **fornecedor novo é dado, não
código**.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.agent import llm
from src.agent.contratos import Config, ModoNaoSuportado
from src.agent.provedores import (FAMILIAS, PADROES, REGISTRO, PerfilProvedor,
                                  criar_provedor, perfil, provedor_do_modelo,
                                  registrar)
from src.agent.provedores.anthropic import ProvedorAnthropic
from src.agent.provedores.esquemas import (_ExtratorDeCampo, esquema_de_decisao,
                                           esquema_openai)
from src.agent.provedores.ollama import ProvedorOllama
from src.agent.provedores.openai_compat import ProvedorOpenAICompat

RAIZ = Path(__file__).resolve().parents[1]

FERRAMENTAS = [{
    "name": "event_effect",
    "description": "efeito do mês",
    "parameters": {"type": "object",
                   "properties": {"mes": {"type": "integer", "minimum": 1,
                                          "maximum": 12},
                                  "loja": {"type": "string"}},
                   "required": ["mes"]},
}]


@pytest.fixture(autouse=True)
def ambiente_limpo(monkeypatch):
    for v in ["LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL", "LLM_SEED",
              "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY",
              "TOGETHER_API_KEY", "GROQ_API_KEY", "OFL_LLM", "OFL_TOOL_CALLING",
              "OPENROUTER_REFERER", "OPENROUTER_TITLE"]:
        monkeypatch.delenv(v, raising=False)


class TransporteFalso:
    """Guarda o que teria sido enviado e devolve o que o teste mandar."""

    def __init__(self, resposta: dict | None = None, linhas: list[str] | None = None):
        self.resposta = resposta if resposta is not None else {}
        self._linhas = list(linhas or [])
        self.chamadas: list[dict] = []

    def post(self, url, headers, corpo):
        self.chamadas.append({"url": url, "headers": headers, "corpo": corpo})
        return self.resposta

    def linhas(self, url, headers, corpo):
        self.chamadas.append({"url": url, "headers": headers, "corpo": corpo})
        return iter(self._linhas)

    @property
    def ultima(self) -> dict:
        return self.chamadas[-1]


def _provedor(nome, modelo="m", modo="gramatica", **kw):
    p = perfil(nome)
    cfg = Config(provedor=nome, modelo=modelo, base_url=p.base_url, api_key="sk-teste",
                 tool_calling=modo)
    transporte = TransporteFalso(**kw)
    return criar_provedor(cfg, transporte), transporte


# --------------------------------------------------------------------------- #
# a promessa: OpenRouter sem código novo
# --------------------------------------------------------------------------- #
def test_openrouter_e_so_uma_linha_no_registro():
    """OpenRouter é `openai` com outra base_url e outra chave. Nada mais."""
    p = perfil("openrouter")
    assert p is not None
    assert p.familia == "openai"
    assert p.base_url == "https://openrouter.ai/api/v1"
    assert p.env_chave == "OPENROUTER_API_KEY"
    assert PADROES["openrouter"]["base_url"] == "https://openrouter.ai/api/v1"


def test_openrouter_resolve_para_o_adaptador_openai_compativel():
    prov, transporte = _provedor("openrouter", modelo="z-ai/glm-5.2", modo="nativo")
    assert isinstance(prov, ProvedorOpenAICompat)

    transporte.resposta = {"choices": [{"message": {"content": "ok"}}]}
    prov.conversar([{"role": "user", "content": "oi"}], FERRAMENTAS)

    enviado = transporte.ultima
    assert enviado["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert enviado["headers"]["Authorization"] == "Bearer sk-teste"
    assert enviado["corpo"]["model"] == "z-ai/glm-5.2"
    assert enviado["corpo"]["tools"][0]["function"]["name"] == "event_effect"


def test_nenhum_adaptador_tem_ramo_por_fornecedor():
    """A prova negativa: se OpenRouter exigisse um `if`, o roteador não seria roteador.

    Um `elif provedor == "openrouter"` dentro do adaptador passaria em todos os testes
    de comportamento acima — e seria exatamente o defeito que este desenho existe para
    não ter. Então o teste olha o CÓDIGO: nenhum fornecedor OpenAI-compatível pode
    aparecer numa condicional dos adaptadores.
    """
    fornecedores = [n for n, p in REGISTRO.items() if p.familia == "openai"]
    assert "openrouter" in fornecedores
    for arquivo in ["openai_compat.py", "ollama.py", "anthropic.py", "base.py"]:
        fonte = (RAIZ / "src" / "agent" / "provedores" / arquivo).read_text("utf-8")
        codigo = "\n".join(l for l in fonte.splitlines()
                           if not l.lstrip().startswith("#"))
        for nome in fornecedores:
            assert f'== "{nome}"' not in codigo, f"{arquivo} ramifica por {nome}"
            assert f"'{nome}' ==" not in codigo


def test_fornecedor_novo_nao_precisa_de_codigo():
    """Registrar um gateway inédito e conversar com ele, sem editar adaptador nenhum."""
    novo = registrar(PerfilProvedor(
        "gateway_de_teste", "openai", "https://gateway.exemplo/v1", "modelo-x",
        "GATEWAY_API_KEY"))
    try:
        prov, transporte = _provedor("gateway_de_teste", modelo="modelo-x", modo="nativo")
        transporte.resposta = {"choices": [{"message": {"content": "ok"}}]}
        prov.conversar([{"role": "user", "content": "oi"}], [])
        assert isinstance(prov, ProvedorOpenAICompat)
        assert transporte.ultima["url"] == "https://gateway.exemplo/v1/chat/completions"
        assert novo.precisa_chave
    finally:
        REGISTRO.pop("gateway_de_teste", None)


def test_familia_desconhecida_e_recusada_com_a_dica_certa():
    with pytest.raises(ValueError, match="openai"):
        registrar(PerfilProvedor("x", "familia_inventada", "http://x", "m"))


# --------------------------------------------------------------------------- #
# resolução da configuração
# --------------------------------------------------------------------------- #
def test_detectar_config_resolve_openrouter_pela_chave(monkeypatch):
    monkeypatch.setattr(llm, "ollama_no_ar", lambda *a, **k: True)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-teste")
    monkeypatch.setenv("OFL_LLM", "openrouter")
    cfg = llm.detectar_config()
    assert cfg.provedor == "openrouter"
    assert cfg.base_url == "https://openrouter.ai/api/v1"
    assert cfg.api_key == "sk-or-teste"
    # e o modelo padrão é o mais BARATO do roster: um padrão caro num provedor pago
    # é um erro que custa dinheiro de quem só quis experimentar.
    assert cfg.modelo == "inclusionai/ling-2.6-flash"


def test_prefixo_no_modelo_resolve_provedor_e_modelo(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-teste")
    monkeypatch.setenv("LLM_MODEL", "openrouter:z-ai/glm-5.2")
    cfg = llm.detectar_config()
    assert (cfg.provedor, cfg.modelo) == ("openrouter", "z-ai/glm-5.2")


def test_prefixo_nao_come_o_nome_do_modelo_do_ollama(monkeypatch):
    """`qwen3.5:9b` também tem dois-pontos. Se o prefixo valesse sempre, o padrão de
    fábrica viraria provedor `qwen3.5` e modelo `9b`."""
    assert provedor_do_modelo("qwen3.5:9b") is None
    assert provedor_do_modelo("hf.co/unsloth/Llama-3_3:Q3_K_S") is None
    assert provedor_do_modelo("openrouter:z-ai/glm-5.2") == ("openrouter", "z-ai/glm-5.2")
    monkeypatch.setattr(llm, "ollama_no_ar", lambda *a, **k: True)
    monkeypatch.setenv("LLM_MODEL", "qwen3.5:9b")
    assert llm.detectar_config().provedor == "ollama"


def test_provedor_sem_modelo_padrao_pede_o_nome(monkeypatch):
    """vllm e LM Studio servem o que o operador subiu; não há padrão possível."""
    monkeypatch.setenv("OFL_LLM", "vllm")
    with pytest.raises(llm.SemCredencial, match="LLM_MODEL"):
        llm.detectar_config()


def test_todo_perfil_aponta_para_uma_familia_existente():
    assert set(FAMILIAS) == {"ollama", "openai", "anthropic"}
    for nome, p in REGISTRO.items():
        assert p.familia in FAMILIAS, nome


# --------------------------------------------------------------------------- #
# capacidades declaradas — nunca descobertas por 400
# --------------------------------------------------------------------------- #
def test_capacidades_sao_declaradas_por_provedor():
    assert set(ProvedorOllama.CAPACIDADES.modos) == {"gramatica", "nativo", "instructor"}
    assert set(ProvedorOpenAICompat.CAPACIDADES.modos) == {"gramatica", "nativo",
                                                           "instructor"}
    # o /v1/messages não tem response_format nem SDK instalado neste projeto
    assert set(ProvedorAnthropic.CAPACIDADES.modos) == {"gramatica", "nativo"}
    assert ProvedorAnthropic.CAPACIDADES.streaming is False
    assert ProvedorOllama.CAPACIDADES.streaming is True
    assert ProvedorOllama.CAPACIDADES.chave_obrigatoria is False


def test_modo_indisponivel_falha_antes_de_qualquer_http():
    """A recusa tem que vir do adaptador, não do servidor.

    Descobrir por 400 no meio de uma bateria de benchmark produz uma linha de erro
    indistinguível de falha do modelo — e é o que `roster_api.suporta_response_format`
    já evitava por modelo.
    """
    prov, transporte = _provedor("anthropic", modo="instructor")
    with pytest.raises(ModoNaoSuportado, match="gramatica, nativo"):
        prov.conversar([{"role": "user", "content": "oi"}], FERRAMENTAS)
    assert transporte.chamadas == [], "não pode ter tocado a rede"


def test_cliente_expoe_as_capacidades_antes_de_chamar(monkeypatch):
    monkeypatch.setattr(llm, "ollama_no_ar", lambda *a, **k: True)
    cliente = llm.ClienteLLM(Config("ollama", "m", "http://x", "nao-usada"))
    assert cliente.suporta("gramatica") and not cliente.suporta("inventado")
    assert cliente.capacidades.familia == "ollama"


# --------------------------------------------------------------------------- #
# dialeto OpenAI-compatível
# --------------------------------------------------------------------------- #
def test_gramatica_manda_response_format_e_nao_tools():
    prov, transporte = _provedor("openai", modo="gramatica")
    transporte.resposta = {"choices": [{"message": {"content": json.dumps(
        {"acao": "responder", "resposta": "ok"})}}]}
    r = prov.conversar([{"role": "system", "content": "regras"},
                        {"role": "user", "content": "oi"}], FERRAMENTAS)
    assert r.texto == "ok" and not r.quer_ferramenta

    corpo = transporte.ultima["corpo"]
    assert "tools" not in corpo, "a decodificação restrita substitui o tool calling"
    fmt = corpo["response_format"]
    assert fmt["type"] == "json_schema"
    assert fmt["json_schema"]["strict"] is True
    assert fmt["json_schema"]["schema"] == esquema_openai(esquema_de_decisao(FERRAMENTAS))
    papeis = [m["role"] for m in corpo["messages"]]
    assert papeis == ["system", "system", "user"]
    assert "PROTOCOLO" in corpo["messages"][1]["content"]


def test_gramatica_le_chamada_de_ferramenta():
    prov, transporte = _provedor("openai", modo="gramatica")
    transporte.resposta = {"choices": [{"message": {"content": json.dumps(
        {"acao": "chamar_ferramenta", "ferramenta": "event_effect",
         "argumentos": {"mes": 12}})}}]}
    r = prov.conversar([{"role": "user", "content": "oi"}], FERRAMENTAS)
    assert r.quer_ferramenta
    assert (r.chamadas[0].nome, r.chamadas[0].argumentos) == ("event_effect", {"mes": 12})
    assert r.chamadas[0].id, "o laço do agente precisa de um id"


def test_nativo_serializa_ida_e_volta_de_ferramenta():
    from src.agent.contratos import ChamadaFerramenta

    prov, transporte = _provedor("openai", modo="nativo")
    transporte.resposta = {"choices": [{"message": {"content": "ok"}}]}
    prov.conversar([
        {"role": "user", "content": "efeito de dezembro?"},
        {"role": "assistant", "content": "",
         "tool_calls": [ChamadaFerramenta("id1", "event_effect", {"mes": 12})]},
        {"role": "tool", "tool_call_id": "id1", "name": "event_effect",
         "content": '{"resultado": 1}'},
    ], FERRAMENTAS)
    msgs = transporte.ultima["corpo"]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "tool"]
    # `arguments` vai como STRING JSON neste dialeto — é a diferença que quebra calada
    assert json.loads(msgs[1]["tool_calls"][0]["function"]["arguments"]) == {"mes": 12}
    assert msgs[2]["tool_call_id"] == "id1"


def test_cabecalhos_do_openrouter_so_aparecem_quando_pedidos(monkeypatch):
    prov, transporte = _provedor("openrouter", modo="nativo")
    transporte.resposta = {"choices": [{"message": {"content": "ok"}}]}
    prov.conversar([{"role": "user", "content": "oi"}], [])
    assert "HTTP-Referer" not in transporte.ultima["headers"]

    monkeypatch.setenv("OPENROUTER_REFERER", "https://exemplo")
    monkeypatch.setenv("OPENROUTER_TITLE", "mall-revenue")
    prov.conversar([{"role": "user", "content": "oi"}], [])
    assert transporte.ultima["headers"]["HTTP-Referer"] == "https://exemplo"
    assert transporte.ultima["headers"]["X-Title"] == "mall-revenue"


# --------------------------------------------------------------------------- #
# streaming — generalizado, e declarado onde não existe
# --------------------------------------------------------------------------- #
def _sse(*eventos: dict) -> list[str]:
    return [f"data: {json.dumps(e)}" for e in eventos] + ["data: [DONE]"]


def test_sse_remonta_o_texto_e_avisa_a_tela():
    linhas = _sse(
        {"choices": [{"delta": {"content": "O maior "}}]},
        {"choices": [{"delta": {"content": "é a Loja 3."}}]},
        {"choices": [{"delta": {}, "finish_reason": "stop"}], "usage": {"total_tokens": 9}},
    )
    prov, _ = _provedor("openai", modo="nativo", linhas=linhas)
    vistos: list[str] = []
    r = prov.conversar([{"role": "user", "content": "oi"}], [], ao_token=vistos.append)
    assert r.texto == "O maior é a Loja 3."
    assert vistos == ["O maior ", "é a Loja 3."]
    assert r.bruto["usage"]["total_tokens"] == 9


def test_sse_remonta_tool_call_fatiado_por_indice():
    """`arguments` chega em pedaços de string que só fazem sentido concatenados."""
    linhas = _sse(
        {"choices": [{"delta": {"tool_calls": [
            {"index": 0, "id": "call_1", "function": {"name": "event_effect",
                                                      "arguments": '{"me'}}]}}]},
        {"choices": [{"delta": {"tool_calls": [
            {"index": 0, "function": {"arguments": 's": 12}'}}]}}]},
    )
    prov, _ = _provedor("openai", modo="nativo", linhas=linhas)
    r = prov.conversar([{"role": "user", "content": "oi"}], [], ao_token=lambda _: None)
    assert r.quer_ferramenta
    assert r.chamadas[0].argumentos == {"mes": 12}
    assert r.chamadas[0].id == "call_1"


def test_sse_ignora_keepalive_e_lixo_de_proxy():
    linhas = [": ping", "", "data: nao-e-json",
              'data: {"choices":[{"delta":{"content":"ok"}}]}', "data: [DONE]"]
    prov, _ = _provedor("openai", modo="nativo", linhas=linhas)
    r = prov.conversar([{"role": "user", "content": "oi"}], [], ao_token=lambda _: None)
    assert r.texto == "ok"


def test_ndjson_do_ollama_continua_remontando():
    linhas = [json.dumps({"message": {"content": '{"acao":"responder","resposta":"O '}}),
              json.dumps({"message": {"content": 'pico é dezembro."}'}}),
              json.dumps({"message": {"content": ""}, "done": True, "eval_count": 42})]
    p = perfil("ollama")
    cfg = Config("ollama", "qwen3.5:9b", p.base_url, "nao-usada", tool_calling="gramatica")
    transporte = TransporteFalso(linhas=linhas)
    prov = criar_provedor(cfg, transporte)
    vistos: list[str] = []
    r = prov.conversar([{"role": "user", "content": "oi"}], FERRAMENTAS,
                       ao_token=vistos.append)
    assert r.texto == "O pico é dezembro."
    # O extrator deixa passar SÓ o conteúdo de `resposta`: nada de `{"acao":...`
    assert "".join(vistos) == "O pico é dezembro."
    assert r.bruto["eval_count"] == 42
    assert transporte.ultima["corpo"]["stream"] is True


def test_provedor_que_nao_transmite_ignora_o_gancho():
    """Declarado em `capacidades.streaming`; o agente não precisa saber de nada."""
    prov, transporte = _provedor("anthropic", modo="nativo")
    transporte.resposta = {"content": [{"type": "text", "text": "ok"}]}
    vistos: list[str] = []
    r = prov.conversar([{"role": "user", "content": "oi"}], [], ao_token=vistos.append)
    assert r.texto == "ok" and vistos == []


# --------------------------------------------------------------------------- #
# anthropic: os dois modos são dois corpos diferentes
# --------------------------------------------------------------------------- #
def test_anthropic_gramatica_manda_strict_e_esquema_limpo():
    prov, transporte = _provedor("anthropic", modo="gramatica")
    transporte.resposta = {"content": [{"type": "text", "text": "ok"}]}
    prov.conversar([{"role": "user", "content": "oi"}], FERRAMENTAS)
    ferramenta = transporte.ultima["corpo"]["tools"][0]
    assert ferramenta["strict"] is True
    assert "minimum" not in json.dumps(ferramenta["input_schema"])
    assert ferramenta["input_schema"]["additionalProperties"] is False


def test_anthropic_nativo_nao_manda_strict_e_preserva_a_faixa():
    """Sem a garantia do servidor, a faixa no schema volta a valer como instrução."""
    prov, transporte = _provedor("anthropic", modo="nativo")
    transporte.resposta = {"content": [{"type": "text", "text": "ok"}]}
    prov.conversar([{"role": "user", "content": "oi"}], FERRAMENTAS)
    ferramenta = transporte.ultima["corpo"]["tools"][0]
    assert "strict" not in ferramenta
    assert ferramenta["input_schema"]["properties"]["mes"]["maximum"] == 12


# --------------------------------------------------------------------------- #
# esquema_openai: o terceiro dialeto de JSON Schema
# --------------------------------------------------------------------------- #
def test_esquema_openai_troca_oneof_por_anyof():
    saida = esquema_openai(esquema_de_decisao(FERRAMENTAS))
    assert "anyOf" in saida and "oneOf" not in json.dumps(saida)


def test_esquema_openai_troca_const_por_enum_com_tipo():
    ramo = esquema_openai(esquema_de_decisao(FERRAMENTAS))["anyOf"][0]
    acao = ramo["properties"]["acao"]
    assert acao == {"enum": ["chamar_ferramenta"], "type": "string"}


def test_esquema_openai_exige_todas_as_propriedades_em_required():
    """É o oposto do contrato da Anthropic, e o motivo de existirem duas funções."""
    ramo = esquema_openai(esquema_de_decisao(FERRAMENTAS))["anyOf"][0]
    args = ramo["properties"]["argumentos"]
    assert set(args["required"]) == set(args["properties"])
    # `loja` era opcional; a forma documentada de manter isso é torná-lo anulável
    assert args["properties"]["loja"]["type"] == ["string", "null"]
    # `mes` já era obrigatório na origem, então NÃO vira anulável — senão a
    # adaptação afrouxaria o contrato em vez de traduzi-lo
    assert args["properties"]["mes"]["type"] == "integer"


def test_esquema_openai_remove_as_restricoes_que_o_strict_recusa():
    saida = esquema_openai(esquema_de_decisao(FERRAMENTAS))
    assert "minimum" not in json.dumps(saida)
    assert "maximum" not in json.dumps(saida)


# --------------------------------------------------------------------------- #
# _ExtratorDeCampo — a projeção do JSON restrito para a tela
# --------------------------------------------------------------------------- #
def _extrair(*pedacos: str) -> str:
    saida: list[str] = []
    extrator = _ExtratorDeCampo("resposta")
    for p in pedacos:
        extrator.alimentar(p, saida.append)
    return "".join(saida)


def test_extrator_deixa_passar_so_o_campo():
    assert _extrair('{"acao":"responder","resposta":"O maior é a Loja 3."}') == \
        "O maior é a Loja 3."


def test_extrator_atravessa_pedaco_partido_no_meio_da_abertura():
    assert _extrair('{"acao":"responder","resp', 'osta":"oi"}') == "oi"


def test_extrator_desescapa_o_que_o_json_escapa():
    assert _extrair(r'{"resposta":"linha\numa \"aspa\" e \\ barra"}') == \
        'linha\numa "aspa" e \\ barra'


def test_extrator_le_sequencia_unicode_partida():
    assert _extrair(r'{"resposta":"m\u0', r'0eas"}') == "mês"


def test_extrator_para_na_aspa_de_fechamento_e_ignora_o_resto():
    assert _extrair('{"resposta":"fim"}', 'lixo depois') == "fim"


def test_extrator_nao_emite_nada_numa_chamada_de_ferramenta():
    """Numa decisão `chamar_ferramenta` o campo nunca aparece — e não há resposta
    ainda, então tela parada é o comportamento certo."""
    assert _extrair('{"acao":"chamar_ferramenta","ferramenta":"event_effect",'
                    '"argumentos":{"mes":12}}') == ""
