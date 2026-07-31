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
from dataclasses import dataclass, field
from typing import Any

import httpx

TIMEOUT = float(os.getenv("LLM_TIMEOUT", "180"))

PADROES = {
    "ollama": {"base_url": "http://localhost:11434", "model": "llama3.1:latest"},
    "openai": {"base_url": "https://api.openai.com/v1", "model": "gpt-4o"},
    "anthropic": {"base_url": "https://api.anthropic.com", "model": "claude-sonnet-5"},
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

    Ordem: LLM_PROVIDER explícito > chave de API presente > Ollama local.
    O local é o último da fila mas é o que roda de fábrica, porque é o único que não
    depende de credencial.
    """
    provedor = (os.getenv("LLM_PROVIDER") or "auto").strip().lower()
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
                "Suba com `ollama serve` (e `ollama pull llama3.1`), ou use o modo "
                "offline (`--offline`), que chama as ferramentas direto sem LLM."
            )
        chave = "nao-usada"
    else:
        chave = chave or os.getenv(CHAVES_CONHECIDAS.get(provedor, ""), "").strip()
        if not chave:
            raise SemCredencial(
                f"Provedor '{provedor}' selecionado mas sem chave. Defina LLM_API_KEY ou "
                f"{CHAVES_CONHECIDAS.get(provedor, 'a variável do provedor')}."
            )

    return Config(
        provedor=provedor,
        modelo=os.getenv("LLM_MODEL", "").strip() or PADROES[provedor]["model"],
        base_url=(os.getenv("LLM_BASE_URL", "").strip()
                  or PADROES[provedor]["base_url"]).rstrip("/"),
        api_key=chave,
        max_tokens=int(os.getenv("LLM_MAX_TOKENS", "1500")),
        temperatura=float(os.getenv("LLM_TEMPERATURA", "0")),
    )


class ClienteLLM:
    """Fala `conversar(mensagens, ferramentas)` e devolve RespostaLLM, seja qual for o dialeto.

    Formato interno de mensagem (estilo OpenAI, convertido na borda):
      {"role": "system"|"user"|"assistant"|"tool", "content": str,
       "tool_calls": [ChamadaFerramenta], "tool_call_id": str, "name": str}
    """

    def __init__(self, config: Config | None = None) -> None:
        self.config = config or detectar_config()

    # ------------------------------------------------------------------ #
    def conversar(self, mensagens: list[dict], ferramentas: list[dict]) -> RespostaLLM:
        if self.config.provedor == "anthropic":
            return self._anthropic(mensagens, ferramentas)
        if self.config.provedor == "ollama":
            return self._ollama(mensagens, ferramentas)
        return self._openai(mensagens, ferramentas)

    # ------------------------------------------------------------------ #
    def _ollama(self, mensagens: list[dict], ferramentas: list[dict]) -> RespostaLLM:
        """Dialeto nativo do Ollama (`/api/chat`).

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
            "stream": False,
            "options": {"temperature": self.config.temperatura,
                        "num_predict": self.config.max_tokens},
        }
        if ferramentas:
            corpo["tools"] = [{"type": "function", "function": f} for f in ferramentas]

        dados = self._post(f"{self.config.base_url}/api/chat",
                           {"Content-Type": "application/json"}, corpo)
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
    def _post(self, url: str, headers: dict, corpo: dict) -> dict:
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.post(url, headers=headers, json=corpo)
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
            "temperature": self.config.temperatura,
        }
        if ferramentas:
            corpo["tools"] = [{"name": f["name"], "description": f["description"],
                               "input_schema": f["parameters"]} for f in ferramentas]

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
