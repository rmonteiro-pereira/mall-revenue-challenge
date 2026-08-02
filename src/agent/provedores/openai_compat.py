"""Adaptador do dialeto `/chat/completions` — o que cobre quase todo mundo.

Um adaptador, muitos fornecedores: OpenAI, OpenRouter, Together, Groq, Fireworks,
DeepSeek, vLLM, LM Studio, e o próprio Ollama pela sua porta `/v1`. Todos falam
`/chat/completions`; o que muda entre eles é `base_url`, a variável de ambiente da
chave, e o catálogo de modelos — três dados de **configuração**, não três caminhos
de código.

É o teste que o desenho tinha que passar: **OpenRouter funciona sem código novo.**
Ele é `https://openrouter.ai/api/v1` + `OPENROUTER_API_KEY`, e nada mais. Se
acrescentar um fornecedor exigisse um `elif` aqui dentro, o roteador não seria
roteador.
"""

from __future__ import annotations

import json
import os
import uuid

from ..contratos import Capacidades, ChamadaFerramenta, RespostaLLM
from .base import AoToken, Provedor
from .esquemas import (_ExtratorDeCampo, esquema_de_decisao, esquema_openai,
                       ler_decisao, protocolo_de_decisao)
from .ollama import inserir_protocolo, mensagens_como_texto
from .transporte import eventos_sse

NOME_DO_ESQUEMA = "decisao_do_agente"


class ProvedorOpenAICompat(Provedor):
    """`POST {base_url}/chat/completions`, nos três modos."""

    familia = "openai"
    CAPACIDADES = Capacidades(
        familia="openai",
        modos=("gramatica", "nativo", "instructor"),
        streaming=True,
        chave_obrigatoria=True,
        # `response_format: {"type": "json_schema", "strict": true}` é o equivalente
        # da gramática do Ollama neste dialeto: o servidor garante que a saída valida
        # contra o schema. O `strict` cobra um schema mais restrito — ver
        # `esquemas.esquema_openai`, que faz a adaptação.
        json_schema_estrito=True,
    )

    # ------------------------------------------------------------------ #
    def conversar(self, mensagens: list[dict], ferramentas: list[dict],
                  ao_token: AoToken = None) -> RespostaLLM:
        modo = self.exigir_modo(self.config.tool_calling)
        if modo == "instructor":
            from .instrutor import conversar_com_instructor
            return conversar_com_instructor(self, mensagens, ferramentas)
        if modo == "nativo":
            return self._nativo(mensagens, ferramentas, ao_token)
        return self._gramatica(mensagens, ferramentas, ao_token)

    # ------------------------------------------------------------------ #
    def _gramatica(self, mensagens: list[dict], ferramentas: list[dict],
                   ao_token: AoToken = None) -> RespostaLLM:
        """Decodificação restrita por `response_format`.

        Mesma ideia do `format` do Ollama, outro nome e outro dialeto de schema. O
        histórico é achatado em texto pelo mesmo caminho do Ollama
        (`mensagens_como_texto`) porque no modo restrito não existe papel `tool`: a
        decisão anterior do assistente É o JSON que ele emitiu.
        """
        msgs = mensagens_como_texto(mensagens)
        if ferramentas:
            inserir_protocolo(msgs, protocolo_de_decisao(ferramentas))

        transmitir = self.deve_transmitir(ao_token)
        corpo = self._corpo(msgs, transmitir)
        corpo["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": NOME_DO_ESQUEMA,
                "strict": self.capacidades.json_schema_estrito,
                "schema": esquema_openai(esquema_de_decisao(ferramentas)),
            },
        }

        if not transmitir:
            dados = self.transporte.post(self._url(), self._cabecalho(), corpo)
        else:
            extrator = _ExtratorDeCampo("resposta")
            dados = self._acumular(corpo, lambda d: extrator.alimentar(d, ao_token))

        conteudo = self._mensagem(dados).get("content") or ""
        decisao = ler_decisao(conteudo)
        if decisao is None:
            return RespostaLLM(conteudo, [], dados)
        acao, nome, args = decisao
        if acao == "chamar_ferramenta":
            return RespostaLLM("", [ChamadaFerramenta(
                f"gram_{uuid.uuid4().hex[:8]}", nome, args)], dados)
        return RespostaLLM(args.get("resposta", ""), [], dados)

    # ------------------------------------------------------------------ #
    def _nativo(self, mensagens: list[dict], ferramentas: list[dict],
                ao_token: AoToken = None) -> RespostaLLM:
        msgs = []
        for m in mensagens:
            if m["role"] == "assistant" and m.get("tool_calls"):
                msgs.append({
                    "role": "assistant",
                    "content": m.get("content") or None,
                    "tool_calls": [
                        {"id": c.id, "type": "function",
                         "function": {"name": c.nome,
                                      "arguments": json.dumps(c.argumentos,
                                                              ensure_ascii=False)}}
                        for c in m["tool_calls"]],
                })
            elif m["role"] == "tool":
                msgs.append({"role": "tool", "tool_call_id": m["tool_call_id"],
                             "content": m["content"]})
            else:
                msgs.append({"role": m["role"], "content": m.get("content", "")})

        transmitir = self.deve_transmitir(ao_token)
        corpo = self._corpo(msgs, transmitir)
        if ferramentas:
            corpo["tools"] = [{"type": "function", "function": f} for f in ferramentas]
            corpo["tool_choice"] = "auto"

        dados = (self.transporte.post(self._url(), self._cabecalho(), corpo)
                 if not transmitir else self._acumular(corpo, ao_token))

        msg = self._mensagem(dados)
        chamadas = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function", {}) or {}
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            chamadas.append(ChamadaFerramenta(tc.get("id") or fn.get("name", "0"),
                                              fn.get("name", ""), args))
        return RespostaLLM(msg.get("content") or "", chamadas, dados)

    # ------------------------------------------------------------------ #
    def _url(self) -> str:
        return f"{self.config.base_url}/chat/completions"

    def _cabecalho(self) -> dict:
        cab = {"Authorization": f"Bearer {self.config.api_key}",
               "Content-Type": "application/json"}
        # O OpenRouter atribui a chamada a um app quando estes cabeçalhos vêm; são
        # opcionais e ignorados por todo mundo que não é OpenRouter, o que é
        # exatamente a propriedade que permite um adaptador só.
        if (referer := os.getenv("OPENROUTER_REFERER", "").strip()):
            cab["HTTP-Referer"] = referer
        if (titulo := os.getenv("OPENROUTER_TITLE", "").strip()):
            cab["X-Title"] = titulo
        return cab

    def _corpo(self, msgs: list[dict], transmitir: bool) -> dict:
        corpo = {
            "model": self.config.modelo,
            "messages": msgs,
            "temperature": self.config.temperatura,
            "max_tokens": self.config.max_tokens,
        }
        if transmitir:
            corpo["stream"] = True
            # Sem isto o último evento não traz `usage`, e o benchmark perde a contagem
            # de tokens justamente na variante que ele quer comparar com a não-streaming.
            corpo["stream_options"] = {"include_usage": True}
        return corpo

    @staticmethod
    def _mensagem(dados: dict) -> dict:
        return (dados.get("choices") or [{}])[0].get("message", {}) or {}

    def _acumular(self, corpo: dict, ao_delta) -> dict:
        """SSE do dialeto OpenAI remontado na forma não-streaming.

        Os deltas de `tool_calls` chegam fatiados por `index`, e o `arguments` vem em
        pedaços de string que só fazem sentido concatenados na ordem. Remontar aqui
        mantém a promessa do transporte: nada acima deste ponto sabe que houve
        streaming.
        """
        pedacos: list[str] = []
        chamadas: dict[int, dict] = {}
        final: dict = {}
        for evento in eventos_sse(
                self.transporte.linhas(self._url(), self._cabecalho(), corpo)):
            if evento.get("usage"):
                final["usage"] = evento["usage"]
            for campo in ("id", "model", "created"):
                if campo in evento:
                    final.setdefault(campo, evento[campo])
            escolha = (evento.get("choices") or [{}])[0]
            delta = escolha.get("delta") or {}
            if (texto := delta.get("content")):
                pedacos.append(texto)
                if ao_delta is not None:
                    ao_delta(texto)
            for tc in delta.get("tool_calls") or []:
                i = tc.get("index", 0)
                alvo = chamadas.setdefault(i, {"id": "", "type": "function",
                                               "function": {"name": "", "arguments": ""}})
                if tc.get("id"):
                    alvo["id"] = tc["id"]
                fn = tc.get("function") or {}
                if fn.get("name"):
                    alvo["function"]["name"] = fn["name"]
                if fn.get("arguments"):
                    alvo["function"]["arguments"] += fn["arguments"]
            if escolha.get("finish_reason"):
                final["finish_reason"] = escolha["finish_reason"]

        mensagem: dict = {"role": "assistant", "content": "".join(pedacos)}
        if chamadas:
            mensagem["tool_calls"] = [chamadas[i] for i in sorted(chamadas)]
        final["choices"] = [{"message": mensagem,
                             "finish_reason": final.pop("finish_reason", None)}]
        return final
