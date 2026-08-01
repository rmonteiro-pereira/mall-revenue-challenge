"""Cliente LLM fino e agnóstico de provedor.

Sem SDK de fabricante: só HTTP. Dois dialetos cobrem praticamente tudo que o Rodrigo
possa ter chave — `openai` fala com qualquer endpoint compatível com
`/chat/completions` (OpenAI, Azure, Groq, OpenRouter, Together, vLLM, Ollama),
`anthropic` fala com `/v1/messages`.

Nada de provedor aparece fora deste arquivo. O resto do agente conversa em um formato
de mensagem interno e não sabe quem está atendendo.
"""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass, field
from typing import Any

import httpx

TIMEOUT = float(os.getenv("LLM_TIMEOUT", "180"))

# Modelo padrão do backend local. A decisão (DECISAO-MODELO-AGENTE.md) fechou:
# qwen2.5:3b aposentado (3B não tem tool calling confiável — o próprio Qwen3.5-4B
# cai para 0,503 no BFCL); Qwen3.6 descartado apesar de mais novo (regressões
# ABERTAS de tool calling, Ollama #16383, cujo modo de falha é a chamada ser
# descartada em silêncio); Qwen3.7 não tem pesos abertos (ollama.com → 404,
# HF → 401). O qwen3.5:9b fica: ~6 GB em Q4, roda em CPU, cabe em notebook de
# 16 GB, BFCL-V4 0,661 vs 0,685 do 27B — 3,5% de tool calling por um terço da
# memória. O 27B (~19-20 GB com KV) é upgrade oportunista via LLM_MODEL para quem
# tem 24 GB de VRAM livres, nunca requisito: a VRAM desta máquina oscilou
# 20,8 → 11,6 → 8,0 GB em meia hora. Com o tool calling por gramática (abaixo),
# a troca de modelo não afeta a correção — só a fluência.
MODELO_OLLAMA_PADRAO = "qwen3.5:9b"

PADROES = {
    "ollama": {"base_url": "http://localhost:11434", "model": MODELO_OLLAMA_PADRAO},
    "openai": {"base_url": "https://api.openai.com/v1", "model": "gpt-4o"},
    "anthropic": {"base_url": "https://api.anthropic.com", "model": "claude-haiku-4-5"},
}
CHAVES_CONHECIDAS = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}

# O Ollama não usa chave. É o padrão de fábrica: a demo roda na máquina do avaliador
# sem credencial nenhuma, sem custo e sem depender de rede na hora da entrevista.
SEM_CHAVE = {"ollama"}


class SemCredencial(RuntimeError):
    """Nenhuma chave de API configurada — o modo offline deve assumir."""


@dataclass
class ChamadaFerramenta:
    id: str
    nome: str
    argumentos: dict[str, Any]


@dataclass
class RespostaLLM:
    texto: str = ""
    chamadas: list[ChamadaFerramenta] = field(default_factory=list)
    bruto: dict = field(default_factory=dict)

    @property
    def quer_ferramenta(self) -> bool:
        return bool(self.chamadas)


@dataclass
class Config:
    provedor: str
    modelo: str
    base_url: str
    api_key: str
    max_tokens: int = 1500
    temperatura: float = 0.0
    # "gramatica" (padrão): decodificação restrita por JSON schema — o sampler não
    # consegue produzir uma chamada malformada. "nativo": o tool calling do backend,
    # mantido como válvula de escape para depurar diferenças de comportamento.
    tool_calling: str = "gramatica"

    @property
    def descricao(self) -> str:
        return f"{self.provedor}:{self.modelo}"


def ollama_no_ar(base_url: str | None = None, timeout: float = 2.0) -> bool:
    """O Ollama está atendendo? Barato o bastante para rodar na detecção de modo."""
    url = (base_url or os.getenv("LLM_BASE_URL", "").strip()
           or PADROES["ollama"]["base_url"]).rstrip("/")
    try:
        with httpx.Client(timeout=timeout) as c:
            return c.get(f"{url}/api/tags").status_code == 200
    except Exception:
        return False


def detectar_config() -> Config:
    """Monta a configuração a partir do ambiente.

    Ordem: OFL_LLM explícito > LLM_PROVIDER explícito > chave de API presente >
    Ollama local. O local é o último da fila mas é o que roda de fábrica, porque é
    o único que não depende de credencial.

    OFL_LLM é o switch de backend da entrega: `ollama` (padrão) ou `anthropic`
    (Claude Haiku 4.5). O caminho anthropic sem chave levanta SemCredencial com
    mensagem clara — no modo auto o agente degrada para offline, nunca estoura.
    """
    provedor = (os.getenv("OFL_LLM") or os.getenv("LLM_PROVIDER") or "auto").strip().lower()
    chave = (os.getenv("LLM_API_KEY") or "").strip()

    if provedor == "auto":
        for cand, env in CHAVES_CONHECIDAS.items():
            if os.getenv(env, "").strip():
                provedor, chave = cand, os.environ[env].strip()
                break
        else:
            provedor = "openai" if chave else "ollama"

    if provedor not in PADROES:
        raise SemCredencial(
            f"Provedor '{provedor}' desconhecido. Use um de: {', '.join(PADROES)}.")

    if provedor in SEM_CHAVE:
        if not ollama_no_ar():
            raise SemCredencial(
                "Ollama não respondeu em "
                f"{os.getenv('LLM_BASE_URL') or PADROES['ollama']['base_url']}. "
                "Suba com `ollama serve` (e `ollama pull qwen3.5:9b`), ou use o modo "
                "offline (`--offline`), que chama as ferramentas direto sem LLM."
            )
        chave = "nao-usada"
    else:
        chave = chave or os.getenv(CHAVES_CONHECIDAS.get(provedor, ""), "").strip()
        if not chave:
            raise SemCredencial(
                f"Provedor '{provedor}' selecionado mas sem chave. Defina LLM_API_KEY ou "
                f"{CHAVES_CONHECIDAS.get(provedor, 'a variável do provedor')}. Sem chave, "
                "o agente segue no modo offline (ferramentas determinísticas, sem LLM)."
            )

    return Config(
        provedor=provedor,
        modelo=os.getenv("LLM_MODEL", "").strip() or PADROES[provedor]["model"],
        base_url=(os.getenv("LLM_BASE_URL", "").strip()
                  or PADROES[provedor]["base_url"]).rstrip("/"),
        api_key=chave,
        max_tokens=int(os.getenv("LLM_MAX_TOKENS", "1500")),
        temperatura=float(os.getenv("LLM_TEMPERATURA", "0")),
        tool_calling=(os.getenv("OFL_TOOL_CALLING", "gramatica").strip().lower()
                      or "gramatica"),
    )


# ------------------------------------------------------------------------- #
# Tool calling por decodificação restrita.
#
# Em vez de confiar no parser de tool calling do backend — cujo modo de falha
# conhecido (Qwen3.6, Ollama #16383) é descartar a chamada em silêncio quando o
# modelo emite XML malformado — o modelo é obrigado, POR GRAMÁTICA no sampler, a
# produzir um único objeto JSON que casa com o esquema abaixo. Um output
# sintaticamente inválido é impossível de amostrar; não é validação posterior.
#
# O que a gramática NÃO resolve: ela garante a FORMA, não a ESCOLHA. O modelo
# ainda pode chamar a ferramenta errada ou passar argumentos semanticamente
# ruins — é por isso que o score de tool calling continua importando na escolha
# do modelo, e por isso as outras duas camadas (ferramentas determinísticas e
# guardrail de proveniência) existem.
# ------------------------------------------------------------------------- #
def opcoes_ollama(config: Config) -> dict:
    """`options` do /api/chat, iguais nos dois caminhos (gramática e nativo).

    `num_ctx` e `keep_alive` são exigências de medição, não de comportamento:
    comparar dois modelos com janelas de contexto diferentes não compara nada, e
    um modelo que descarrega no meio da suíte mede o tempo de carga, não o de
    geração. Ausentes do ambiente, o Ollama decide como sempre decidiu — o padrão
    de entrega não muda.
    """
    opcoes = {"temperature": config.temperatura, "num_predict": config.max_tokens}
    ctx = os.getenv("LLM_NUM_CTX", "").strip()
    if ctx:
        opcoes["num_ctx"] = int(ctx)
    # `seed` também é exigência de medição, e é a que faltava. Com temperatura 0 a
    # amostragem é gulosa, mas o Ollama ainda semeia o RNG por requisição, e o
    # desempate entre logits praticamente iguais muda entre corridas. Sem semente
    # fixa, "rode o comando e você reproduz os números" é uma promessa que o
    # benchmark não podia cumprir.
    #
    # Ausente do ambiente, nada é enviado e o padrão de entrega não muda — quem usa
    # o agente não quer a mesma frase para sempre. Quem MEDE quer.
    semente = os.getenv("LLM_SEED", "").strip()
    if semente:
        opcoes["seed"] = int(semente)
    return opcoes


def keep_alive_ollama() -> str | int | None:
    """`keep_alive` do /api/chat: -1 pina o modelo na VRAM. None = padrão do Ollama."""
    valor = os.getenv("LLM_KEEP_ALIVE", "").strip()
    if not valor:
        return None
    try:
        return int(valor)
    except ValueError:
        return valor


def esquema_de_decisao(ferramentas: list[dict]) -> dict:
    """JSON schema da decisão do modelo: chamar UMA ferramenta, ou responder."""
    responder = {
        "type": "object",
        "properties": {
            "acao": {"const": "responder"},
            "resposta": {"type": "string"},
        },
        "required": ["acao", "resposta"],
        "additionalProperties": False,
    }
    if not ferramentas:
        return responder
    ramos = [
        {
            "type": "object",
            "properties": {
                "acao": {"const": "chamar_ferramenta"},
                "ferramenta": {"const": f["name"]},
                "argumentos": _argumentos_fechados(f["parameters"]),
            },
            "required": ["acao", "ferramenta", "argumentos"],
            "additionalProperties": False,
        }
        for f in ferramentas
    ]
    return {"oneOf": ramos + [responder]}


def _argumentos_fechados(parametros: dict) -> dict:
    """Fecha o objeto de argumentos: chave que a ferramenta não declara não é amostrável.

    O envelope da decisão sempre teve `additionalProperties: False`, mas `argumentos`
    entrava **cru** — então a gramática restringia a decisão (qual ferramenta) e não os
    argumentos, e uma chave inventada podia ser gerada. A ferramenta a rejeitaria depois,
    como erro corrigível; fechar aqui é melhor, porque impede de amostrar em vez de
    remediar — que é a razão de existir a decodificação restrita.

    O que a gramática continua **não** expressando é faixa: GBNF não tem `minimum`/
    `maximum`. Isso não é consertável aqui, e o conserto certo é na ferramenta, que é onde
    "fora da faixa em que o modelo foi estimado" tem significado. Ver `scenario_impact`.

    Copia em vez de mutar: `tools.ESPECIFICACOES` é compartilhado com o caminho nativo e
    com o `protocolo_de_decisao`, e uma mutação aqui vazaria para os dois.
    """
    fechado = dict(parametros)
    fechado.setdefault("additionalProperties", False)
    return fechado


def protocolo_de_decisao(ferramentas: list[dict]) -> str:
    """Instrução de sistema que descreve o protocolo que a gramática impõe."""
    linhas = [
        "PROTOCOLO DE RESPOSTA: responda SEMPRE com um único objeto JSON, em um "
        "destes dois formatos:",
        '1) chamar uma ferramenta: {"acao": "chamar_ferramenta", "ferramenta": '
        '"<nome>", "argumentos": {...}}',
        '2) resposta final ao usuário: {"acao": "responder", "resposta": "<texto>"}',
        "Chame UMA ferramenta por vez; o resultado volta na mensagem seguinte como "
        "'RESULTADO da ferramenta <nome>: ...'. Quando tiver o que precisa, use "
        '"responder". Ferramentas disponíveis:',
    ]
    for f in ferramentas:
        linhas.append(f"- {f['name']}: {f['description']}")
        linhas.append(f"  parâmetros (JSON schema): "
                      f"{json.dumps(f['parameters'], ensure_ascii=False)}")
    return "\n".join(linhas)


# Restrições que o strict tool use do Claude não aceita dentro do input_schema.
# A lista documentada é: restrições numéricas, de comprimento de string, de array, e
# schema recursivo. As de array entraram depois — nenhum schema desta lane usa `minItems`
# hoje, e é justamente por isso que valia incluir: a lista existe para fechar a classe,
# não para cobrir o que já se usa.
_SEM_SUPORTE_ESTRITO = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
                        "multipleOf", "minLength", "maxLength",
                        "minItems", "maxItems", "uniqueItems", "minContains",
                        "maxContains", "minProperties", "maxProperties", "pattern"}


# Famílias em que `temperature`/`top_p`/`top_k` foram removidos e voltam 400.
# Prefixo, não lista fechada: `claude-opus-5`, `claude-opus-5-...`, `claude-sonnet-5` etc.
_PREFIXOS_SEM_AMOSTRAGEM = ("claude-opus-5", "claude-opus-4-7", "claude-opus-4-8",
                            "claude-sonnet-5", "claude-fable-5", "claude-mythos-5")


def _rejeita_amostragem(modelo: str) -> bool:
    return (modelo or "").strip().lower().startswith(_PREFIXOS_SEM_AMOSTRAGEM)


def esquema_estrito(schema: dict) -> dict:
    """Prepara um schema para `strict: true` no /v1/messages.

    O strict tool use garante que `tool_use.input` valida exatamente contra o schema — a
    mesma família de garantia da gramática no Ollama. O contrato documentado é: todo objeto
    precisa de `additionalProperties: false` e de um campo `required`; restrições numéricas,
    de comprimento, de array e schema recursivo não são aceitos e são removidos aqui (as
    ferramentas determinísticas re-validam e devolvem erro corrigível de qualquer forma).

    **`required` NÃO precisa listar todas as propriedades.** Isso foi levantado como risco —
    o strict do OpenAI exige que sim, e se o da Anthropic exigisse também, a primeira chamada
    de ferramenta do backend reserva voltaria 400. Não exige: o `setdefault("required", [])`
    abaixo garante a presença do campo, que é o que o contrato pede, e `loja`/`mes` seguem
    opcionais em `scenario_impact`. Ver CONTRATO-ISSUES #27.
    """
    def limpar(n):
        if isinstance(n, dict):
            saida = {k: limpar(v) for k, v in n.items() if k not in _SEM_SUPORTE_ESTRITO}
            if saida.get("type") == "object":
                saida["additionalProperties"] = False
                saida.setdefault("required", [])
            return saida
        if isinstance(n, list):
            return [limpar(x) for x in n]
        return n

    return limpar(schema)


class _ExtratorDeCampo:
    """Deixa passar só o conteúdo de um campo string, de um JSON que chega em pedaços.

    Existe por causa do caminho de gramática: ali o modelo não emite prosa, emite um
    objeto que casa com `esquema_de_decisao`. Mandar o token cru para a tela mostraria
    `{"acao":"responder","resposta":"O maior…` — pior do que tela parada, porque parece
    defeito do sistema.

    Não é um parser de JSON e não tenta ser. Ele procura a abertura `"<campo>":"` e, a
    partir dali, repassa caractere a caractere até a aspa de fechamento **não escapada**,
    desescapando o que o JSON escapa. Se a ação for `chamar_ferramenta`, o campo nunca
    aparece e nada é emitido — que é o comportamento certo, porque não há resposta ainda.

    O texto autoritativo continua sendo o `json.loads` do payload completo, no fim. Isto
    aqui é só a projeção para a tela; se ficar para trás num caso estranho, o que a
    pessoa vê é menos texto durante a espera, nunca um texto diferente do final.
    """

    _SIMPLES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f",
                '"': '"', "\\": "\\", "/": "/"}

    def __init__(self, campo: str) -> None:
        self._abertura = f'"{campo}"'
        self._antes = ""            # o que veio antes de achar o campo
        self._dentro = False
        self._encerrado = False
        self._escapando = False
        self._hex: str | None = None   # None = não estamos num \uXXXX

    def alimentar(self, pedaco: str, emitir) -> None:
        if self._encerrado:
            return
        if not self._dentro:
            self._antes += pedaco
            achado = self._antes.find(self._abertura)
            if achado < 0:
                # Segura o bastante para a abertura não se perder partida entre pedaços.
                self._antes = self._antes[-len(self._abertura):]
                return
            resto = self._antes[achado + len(self._abertura):].lstrip()
            if not resto.startswith(":"):
                return
            resto = resto[1:].lstrip()
            if not resto.startswith('"'):
                return              # a aspa de abertura ainda não chegou
            self._dentro, self._antes = True, ""
            pedaco = resto[1:]

        saida: list[str] = []
        for ch in pedaco:
            if self._hex is not None:
                self._hex += ch
                if len(self._hex) == 4:
                    try:
                        saida.append(chr(int(self._hex, 16)))
                    except ValueError:
                        pass        # sequência inválida: some da prévia, não do final
                    self._hex = None
                continue
            if self._escapando:
                self._escapando = False
                if ch == "u":
                    self._hex = ""
                else:
                    saida.append(self._SIMPLES.get(ch, ch))
                continue
            if ch == "\\":
                self._escapando = True
                continue
            if ch == '"':
                self._encerrado = True
                break
            saida.append(ch)

        if saida and emitir is not None:
            emitir("".join(saida))


class ClienteLLM:
    """Fala `conversar(mensagens, ferramentas)` e devolve RespostaLLM, seja qual for o dialeto.

    Formato interno de mensagem (estilo OpenAI, convertido na borda):
      {"role": "system"|"user"|"assistant"|"tool", "content": str,
       "tool_calls": [ChamadaFerramenta], "tool_call_id": str, "name": str}
    """

    def __init__(self, config: Config | None = None) -> None:
        self.config = config or detectar_config()

    # ------------------------------------------------------------------ #
    def conversar(self, mensagens: list[dict], ferramentas: list[dict],
                  ao_token=None) -> RespostaLLM:
        """`ao_token` recebe cada pedaço de texto da resposta enquanto ele é gerado.

        Opcional e sem efeito no resultado: sem ele, o caminho é o de antes, com
        `stream: false`. Só os backends locais (Ollama) implementam; OpenAI e Anthropic
        seguem em bloco, porque a demo roda no modelo local e ampliar sem poder medir
        seria promessa sem verificação.
        """
        if self.config.provedor == "anthropic":
            return self._anthropic(mensagens, ferramentas)
        if self.config.provedor == "ollama":
            if self.config.tool_calling == "nativo":
                return self._ollama(mensagens, ferramentas, ao_token)
            return self._ollama_gramatica(mensagens, ferramentas, ao_token)
        return self._openai(mensagens, ferramentas)

    # ------------------------------------------------------------------ #
    def _ollama_gramatica(self, mensagens: list[dict], ferramentas: list[dict],
                          ao_token=None) -> RespostaLLM:
        """Tool calling por gramática no Ollama: `format` = JSON schema no /api/chat.

        O Ollama converte o schema em gramática (GBNF no llama.cpp) e restringe o
        sampler — a resposta é sempre um objeto que casa com esquema_de_decisao().
        Nenhum parser de <tool_call> envolvido, então o modo de falha 'chamada
        descartada em silêncio' não existe neste caminho. Funciona inclusive com
        modelos sem suporte nativo a ferramentas.
        """
        msgs: list[dict] = []
        for m in mensagens:
            if m["role"] == "assistant" and m.get("tool_calls"):
                decisoes = [
                    json.dumps({"acao": "chamar_ferramenta", "ferramenta": c.nome,
                                "argumentos": c.argumentos}, ensure_ascii=False)
                    for c in m["tool_calls"]
                ]
                msgs.append({"role": "assistant", "content": "\n".join(decisoes)})
            elif m["role"] == "tool":
                msgs.append({
                    "role": "user",
                    "content": (f"RESULTADO da ferramenta {m.get('name', '')}: "
                                f"{m['content']}"),
                })
            else:
                msgs.append({"role": m["role"], "content": m.get("content", "")})

        if ferramentas:
            # O protocolo entra depois do último system inicial, antes da conversa.
            pos = 0
            while pos < len(msgs) and msgs[pos]["role"] == "system":
                pos += 1
            msgs.insert(pos, {"role": "system",
                              "content": protocolo_de_decisao(ferramentas)})

        corpo = {
            "model": self.config.modelo,
            "messages": msgs,
            "stream": ao_token is not None,
            "format": esquema_de_decisao(ferramentas),
            "options": opcoes_ollama(self.config),
        }
        if (ka := keep_alive_ollama()) is not None:
            corpo["keep_alive"] = ka
        url = f"{self.config.base_url}/api/chat"
        cab = {"Content-Type": "application/json"}
        if ao_token is None:
            dados = self._post(url, cab, corpo)
        else:
            # Neste caminho o modelo emite JSON, não prosa: a gramática obriga a saída a
            # casar com `esquema_de_decisao`. Mandar os tokens crus para a tela
            # mostraria `{"acao":"responder","resposta":"O maior…` — pior do que uma
            # tela parada, porque parece defeito. `_ExtratorDeCampo` deixa passar só o
            # conteúdo de `resposta`, já desescapado, e nada antes de saber que a ação
            # é responder (numa chamada de ferramenta ele não emite nada).
            extrator = _ExtratorDeCampo("resposta")
            dados = self._post_stream(url, cab, corpo,
                                      lambda d: extrator.alimentar(d, ao_token))
        conteudo = (dados.get("message", {}) or {}).get("content") or ""
        try:
            decisao = json.loads(conteudo)
        except json.JSONDecodeError:
            # Só alcançável se o backend ignorar `format`; degrada para texto.
            return RespostaLLM(conteudo, [], dados)
        if isinstance(decisao, dict) and decisao.get("acao") == "chamar_ferramenta":
            args = decisao.get("argumentos")
            chamada = ChamadaFerramenta(
                f"gram_{uuid.uuid4().hex[:8]}",
                str(decisao.get("ferramenta") or ""),
                args if isinstance(args, dict) else {},
            )
            return RespostaLLM("", [chamada], dados)
        if isinstance(decisao, dict):
            return RespostaLLM(str(decisao.get("resposta") or ""), [], dados)
        return RespostaLLM(conteudo, [], dados)

    # ------------------------------------------------------------------ #
    def _ollama(self, mensagens: list[dict], ferramentas: list[dict],
                ao_token=None) -> RespostaLLM:
        """Dialeto nativo do Ollama (`/api/chat`) — válvula de escape.

        Caminho legado, acionado só com OFL_TOOL_CALLING=nativo: depende do parser
        de tool calling do backend, exatamente o que a gramática elimina. Mantido
        para depurar diferenças de comportamento entre os dois caminhos.

        Difere do OpenAI em três pontos que quebram silenciosamente se ignorados:
          * `tool_calls` não têm `id` — o laço do agente precisa de um, então geramos;
          * `arguments` vem como objeto já decodificado, não string JSON;
          * a resposta de ferramenta é `{"role": "tool", "content": ...}` sem
            `tool_call_id`, e o modelo casa pela ordem.
        """
        msgs: list[dict] = []
        for m in mensagens:
            if m["role"] == "assistant" and m.get("tool_calls"):
                msgs.append({
                    "role": "assistant",
                    "content": m.get("content") or "",
                    "tool_calls": [{"function": {"name": c.nome, "arguments": c.argumentos}}
                                   for c in m["tool_calls"]],
                })
            elif m["role"] == "tool":
                msgs.append({"role": "tool", "content": m["content"],
                             "name": m.get("name", "")})
            else:
                msgs.append({"role": m["role"], "content": m.get("content", "")})

        corpo = {
            "model": self.config.modelo,
            "messages": msgs,
            "stream": ao_token is not None,
            "options": opcoes_ollama(self.config),
        }
        if (ka := keep_alive_ollama()) is not None:
            corpo["keep_alive"] = ka
        if ferramentas:
            corpo["tools"] = [{"type": "function", "function": f} for f in ferramentas]

        url = f"{self.config.base_url}/api/chat"
        cab = {"Content-Type": "application/json"}
        # Caminho nativo: o conteúdo já é prosa, então o delta vai direto para a tela.
        dados = (self._post(url, cab, corpo) if ao_token is None
                 else self._post_stream(url, cab, corpo, ao_token))
        msg = dados.get("message", {}) or {}
        chamadas = []
        for i, tc in enumerate(msg.get("tool_calls") or []):
            fn = tc.get("function", {}) or {}
            args = fn.get("arguments")
            if isinstance(args, str):                       # algumas versões mandam string
                try:
                    args = json.loads(args or "{}")
                except json.JSONDecodeError:
                    args = {}
            chamadas.append(ChamadaFerramenta(tc.get("id") or f"ollama_{i}",
                                              fn.get("name", ""), args or {}))
        return RespostaLLM(msg.get("content") or "", chamadas, dados)

    # ------------------------------------------------------------------ #
    def _post_stream(self, url: str, headers: dict, corpo: dict,
                     ao_delta) -> dict:
        """POST com `stream: true`, devolvendo o MESMO dict que `_post` devolveria.

        O Ollama responde NDJSON: uma linha por token, cada uma
        `{"message":{"content":"…"},"done":false}`, e a última com `done:true` mais as
        estatísticas. Aqui os pedaços são acumulados e remontados na forma não-streaming,
        para que todo o resto do código — parser de tool call, guardrail, serialização —
        não saiba que houve streaming. Streaming é assunto de transporte.

        `ao_delta` recebe cada pedaço de texto no instante em que chega. Medido nesta
        base: 100% do tempo do turno é geração, e a ida que redige gasta 20 a 36 s. Não
        há o que encurtar; o que dá para mudar é a tela deixar de ficar parada.
        """
        pedacos: list[str] = []
        chamadas_cruas: list[dict] = []
        final: dict = {}
        with httpx.Client(timeout=TIMEOUT) as c:
            with c.stream("POST", url, headers=headers, json=corpo) as r:
                if r.status_code >= 400:
                    r.read()
                    self._levantar_erro_http(r.status_code, r.text)
                for linha in r.iter_lines():
                    if not linha.strip():
                        continue
                    try:
                        evento = json.loads(linha)
                    except json.JSONDecodeError:
                        continue        # keep-alive ou lixo de proxy: ignorar é correto
                    msg = evento.get("message") or {}
                    if (texto := msg.get("content")):
                        pedacos.append(texto)
                        if ao_delta is not None:
                            ao_delta(texto)
                    if msg.get("tool_calls"):
                        chamadas_cruas.extend(msg["tool_calls"])
                    if evento.get("done"):
                        final = evento

        final = dict(final)
        final["message"] = {"content": "".join(pedacos)}
        if chamadas_cruas:
            final["message"]["tool_calls"] = chamadas_cruas
        return final

    def _levantar_erro_http(self, status: int, texto: str) -> None:
        if status in (401, 403):
            raise SemCredencial(
                f"{self.config.descricao} recusou a credencial (HTTP {status}). "
                f"A chave em {CHAVES_CONHECIDAS.get(self.config.provedor, 'LLM_API_KEY')} "
                "existe mas não é aceita — expirada, revogada ou de outro projeto. "
                "O agente segue no modo offline (ferramentas determinísticas, sem LLM)."
            )
        raise RuntimeError(f"{self.config.descricao} respondeu {status}: {texto[:400]}")

    def _post(self, url: str, headers: dict, corpo: dict) -> dict:
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.post(url, headers=headers, json=corpo)
        if r.status_code in (401, 403):
            # Chave inválida degradava PIOR que chave ausente: sem chave o agente cai
            # para offline com mensagem clara e exit 0; com chave inválida ele ia online,
            # tomava 401 e imprimia o corpo do erro. Numa demo ao vivo isso aparecia como
            # "✗ guardrail BLOQUEOU … órfãos: ['4','5','401']" — os órfãos eram os dígitos
            # da própria mensagem de erro, e o painel lia como o guardrail quebrando.
            #
            # 401/403 é exatamente o que SemCredencial já significa ("a credencial não
            # serve"), então os dois estados passam a degradar pelo mesmo caminho. E o
            # corpo da resposta NÃO entra na mensagem: é dele que saíam os dígitos, e ele
            # pode carregar fragmento de chave. Ver CONTRATO-ISSUES #25.
            raise SemCredencial(
                f"{self.config.descricao} recusou a credencial (HTTP {r.status_code}). "
                f"A chave em {CHAVES_CONHECIDAS.get(self.config.provedor, 'LLM_API_KEY')} "
                "existe mas não é aceita — expirada, revogada ou de outro projeto. "
                "O agente segue no modo offline (ferramentas determinísticas, sem LLM)."
            )
        if r.status_code >= 400:
            raise RuntimeError(
                f"{self.config.descricao} respondeu {r.status_code}: {r.text[:400]}")
        return r.json()

    # ------------------------------------------------------------------ #
    def _openai(self, mensagens: list[dict], ferramentas: list[dict]) -> RespostaLLM:
        msgs = []
        for m in mensagens:
            if m["role"] == "assistant" and m.get("tool_calls"):
                msgs.append({
                    "role": "assistant",
                    "content": m.get("content") or None,
                    "tool_calls": [
                        {"id": c.id, "type": "function",
                         "function": {"name": c.nome,
                                      "arguments": json.dumps(c.argumentos, ensure_ascii=False)}}
                        for c in m["tool_calls"]],
                })
            elif m["role"] == "tool":
                msgs.append({"role": "tool", "tool_call_id": m["tool_call_id"],
                             "content": m["content"]})
            else:
                msgs.append({"role": m["role"], "content": m.get("content", "")})

        corpo = {
            "model": self.config.modelo,
            "messages": msgs,
            "temperature": self.config.temperatura,
            "max_tokens": self.config.max_tokens,
        }
        if ferramentas:
            corpo["tools"] = [{"type": "function", "function": f} for f in ferramentas]
            corpo["tool_choice"] = "auto"

        dados = self._post(f"{self.config.base_url}/chat/completions",
                           {"Authorization": f"Bearer {self.config.api_key}",
                            "Content-Type": "application/json"}, corpo)
        msg = (dados.get("choices") or [{}])[0].get("message", {}) or {}
        chamadas = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function", {})
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            chamadas.append(ChamadaFerramenta(tc.get("id", fn.get("name", "0")),
                                              fn.get("name", ""), args))
        return RespostaLLM(msg.get("content") or "", chamadas, dados)

    # ------------------------------------------------------------------ #
    def _anthropic(self, mensagens: list[dict], ferramentas: list[dict]) -> RespostaLLM:
        sistema = "\n\n".join(m.get("content", "") for m in mensagens if m["role"] == "system")
        msgs: list[dict] = []
        for m in mensagens:
            papel = m["role"]
            if papel == "system":
                continue
            if papel == "assistant" and m.get("tool_calls"):
                blocos: list[dict] = []
                if m.get("content"):
                    blocos.append({"type": "text", "text": m["content"]})
                blocos += [{"type": "tool_use", "id": c.id, "name": c.nome, "input": c.argumentos}
                           for c in m["tool_calls"]]
                msgs.append({"role": "assistant", "content": blocos})
            elif papel == "tool":
                bloco = {"type": "tool_result", "tool_use_id": m["tool_call_id"],
                         "content": m["content"]}
                if msgs and msgs[-1]["role"] == "user" and isinstance(msgs[-1]["content"], list):
                    msgs[-1]["content"].append(bloco)   # agrupa resultados no mesmo turno
                else:
                    msgs.append({"role": "user", "content": [bloco]})
            else:
                msgs.append({"role": papel, "content": m.get("content", "")})

        corpo = {
            "model": self.config.modelo,
            "system": sistema,
            "messages": msgs,
            "max_tokens": self.config.max_tokens,
        }
        # `temperature` é aceito no haiku-4-5, que é o padrão desta lane, e REJEITADO com
        # 400 nos modelos mais novos (Opus 5 / Fable 5 / Opus 4.8 / 4.7, Sonnet 5), onde os
        # parâmetros de amostragem foram removidos. Como `LLM_MODEL` é variável de ambiente,
        # um avaliador que apontasse para um modelo novo tomava 400 na primeira chamada —
        # a mesma classe de falha que a hipótese do achado 6 levantou, só que num campo
        # diferente. Mandar só onde é aceito preserva a determinismo (temperatura 0) no
        # caminho padrão sem quebrar o outro. Ver CONTRATO-ISSUES #27.
        if not _rejeita_amostragem(self.config.modelo):
            corpo["temperature"] = self.config.temperatura
        if ferramentas:
            # strict: true — o servidor garante que tool_use.input valida exatamente
            # contra o schema. É o equivalente, no /v1/messages, da gramática que o
            # caminho Ollama impõe no sampler.
            corpo["tools"] = [{"name": f["name"], "description": f["description"],
                               "strict": True,
                               "input_schema": esquema_estrito(f["parameters"])}
                              for f in ferramentas]

        dados = self._post(f"{self.config.base_url}/v1/messages",
                           {"x-api-key": self.config.api_key,
                            "anthropic-version": "2023-06-01",
                            "content-type": "application/json"}, corpo)
        texto, chamadas = "", []
        for bloco in dados.get("content") or []:
            if bloco.get("type") == "text":
                texto += bloco.get("text", "")
            elif bloco.get("type") == "tool_use":
                chamadas.append(ChamadaFerramenta(bloco.get("id", ""), bloco.get("name", ""),
                                                  bloco.get("input") or {}))
        return RespostaLLM(texto, chamadas, dados)


def disponivel() -> bool:
    """Há credencial configurada? Decide entre modo online e offline."""
    try:
        detectar_config()
        return True
    except SemCredencial:
        return False
