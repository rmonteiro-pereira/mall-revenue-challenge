"""Adaptador do `/v1/messages` da Anthropic.

Duas particularidades que não existem em nenhum outro dialeto e que quebram em
silêncio se ignoradas: o `system` é campo do corpo e não uma mensagem, e os
resultados de ferramenta são BLOCOS dentro de uma mensagem de usuário, agrupados
quando são do mesmo turno.
"""

from __future__ import annotations

from ..contratos import Capacidades, ChamadaFerramenta, RespostaLLM
from .base import AoToken, Provedor
from .esquemas import esquema_estrito

# Famílias em que `temperature`/`top_p`/`top_k` foram removidos e voltam 400.
# Prefixo, não lista fechada: `claude-opus-5`, `claude-opus-5-...`, `claude-sonnet-5` etc.
_PREFIXOS_SEM_AMOSTRAGEM = ("claude-opus-5", "claude-opus-4-7", "claude-opus-4-8",
                            "claude-sonnet-5", "claude-fable-5", "claude-mythos-5")


def _rejeita_amostragem(modelo: str) -> bool:
    return (modelo or "").strip().lower().startswith(_PREFIXOS_SEM_AMOSTRAGEM)


class ProvedorAnthropic(Provedor):
    """`POST {base_url}/v1/messages`, com strict tool use."""

    familia = "anthropic"
    CAPACIDADES = Capacidades(
        familia="anthropic",
        # Os dois modos existem aqui, e **não são o mesmo corpo com outro nome** — a
        # tradução é que muda. O /v1/messages não tem `response_format`; o que ele tem
        # é `strict` na definição da ferramenta. Então:
        #
        #   gramatica -> `strict: true` + `esquema_estrito`, e o servidor GARANTE que
        #                `tool_use.input` valida contra o schema. É a mesma família de
        #                garantia da gramática do llama.cpp: forma impossível de errar.
        #   nativo    -> sem `strict`, schema como está, e vale o parser do backend.
        #                É a mesma válvula de escape que o Ollama tem, com o mesmo
        #                propósito: comparar o comportamento com e sem a garantia.
        #
        # `instructor` fica de fora porque ele exigiria o SDK da Anthropic, que este
        # projeto não instala — e declarar aqui é o que impede a descoberta por 400.
        modos=("gramatica", "nativo"),
        # O /v1/messages transmite por SSE, e a implementação aqui não transmite. É
        # declarado em vez de prometido: a demo roda no modelo local, e medir o
        # primeiro token de um backend que este projeto não exercita seria promessa
        # sem verificação. `Provedor.deve_transmitir` lê este campo, então o agente
        # simplesmente não liga o gancho — não há caminho que dependa disso.
        streaming=False,
        chave_obrigatoria=True,
        json_schema_estrito=True,
    )

    def conversar(self, mensagens: list[dict], ferramentas: list[dict],
                  ao_token: AoToken = None) -> RespostaLLM:
        modo = self.exigir_modo(self.config.tool_calling)
        sistema = "\n\n".join(m.get("content", "")
                              for m in mensagens if m["role"] == "system")
        msgs: list[dict] = []
        for m in mensagens:
            papel = m["role"]
            if papel == "system":
                continue
            if papel == "assistant" and m.get("tool_calls"):
                blocos: list[dict] = []
                if m.get("content"):
                    blocos.append({"type": "text", "text": m["content"]})
                blocos += [{"type": "tool_use", "id": c.id, "name": c.nome,
                            "input": c.argumentos} for c in m["tool_calls"]]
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
            # caminho Ollama impõe no sampler. No modo `nativo` ele não vai, e o
            # schema segue como está: é justamente a diferença que se quer medir.
            if modo == "gramatica":
                corpo["tools"] = [{"name": f["name"], "description": f["description"],
                                   "strict": True,
                                   "input_schema": esquema_estrito(f["parameters"])}
                                  for f in ferramentas]
            else:
                corpo["tools"] = [{"name": f["name"], "description": f["description"],
                                   "input_schema": f["parameters"]}
                                  for f in ferramentas]

        dados = self.transporte.post(
            f"{self.config.base_url}/v1/messages",
            {"x-api-key": self.config.api_key,
             "anthropic-version": "2023-06-01",
             "content-type": "application/json"}, corpo)

        texto, chamadas = "", []
        for bloco in dados.get("content") or []:
            if bloco.get("type") == "text":
                texto += bloco.get("text", "")
            elif bloco.get("type") == "tool_use":
                chamadas.append(ChamadaFerramenta(bloco.get("id", ""),
                                                  bloco.get("name", ""),
                                                  bloco.get("input") or {}))
        return RespostaLLM(texto, chamadas, dados)
