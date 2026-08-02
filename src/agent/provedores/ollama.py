"""Adaptador do Ollama — `/api/chat`.

O que ficou aqui é o que é DELE e de mais ninguém: `keep_alive`, `num_ctx`, `seed`,
e o `format` que vira gramática GBNF no llama.cpp. Enquanto essas quatro coisas
moravam soltas no módulo do cliente, o arquivo tinha 22 menções a ollama contra 9 a
anthropic e 6 a openai — não era um roteador, era um cliente de Ollama que também
falava com API. Agora é um backend entre outros, e o que é específico dele está
dentro dele.
"""

from __future__ import annotations

import json
import os
import uuid

from ..contratos import Capacidades, ChamadaFerramenta, Config, RespostaLLM
from .base import AoToken, Provedor
from .esquemas import (_ExtratorDeCampo, esquema_de_decisao, ler_decisao,
                       protocolo_de_decisao, recuperar_de_tool_calls)

BASE_URL_PADRAO = "http://localhost:11434"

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
MODELO_PADRAO = "qwen3.5:9b"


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


class ProvedorOllama(Provedor):
    """`/api/chat`, nos modos gramática (padrão) e nativo."""

    familia = "ollama"
    CAPACIDADES = Capacidades(
        familia="ollama",
        # `instructor` entra aqui porque o Ollama publica um endpoint
        # OpenAI-compatível em `/v1`, e é o que torna o terceiro modo verificável de
        # graça: dá para comparar as três estratégias no mesmo modelo, na mesma
        # máquina, sem chave e sem custo.
        modos=("gramatica", "nativo", "instructor"),
        streaming=True,
        chave_obrigatoria=False,
        # O Ollama não tem "strict": ele COMPILA o schema em gramática, que é uma
        # garantia mais forte e não uma variante da mesma. Por isso o campo é falso
        # sem que isso signifique menos garantia — significa que `esquema_estrito`
        # não se aplica a este caminho.
        json_schema_estrito=False,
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

    #: O endpoint OpenAI-compatível do Ollama, para o caminho do instructor. O
    #: `/api/chat` não serve ao SDK da OpenAI, e o `/v1` serve — mesmo servidor,
    #: mesma porta, mesma ausência de chave.
    base_url_openai = property(lambda self: f"{self.config.base_url}/v1")

    # ------------------------------------------------------------------ #
    def _gramatica(self, mensagens: list[dict], ferramentas: list[dict],
                   ao_token: AoToken = None) -> RespostaLLM:
        """Tool calling por gramática: `format` = JSON schema no /api/chat.

        O Ollama converte o schema em gramática (GBNF no llama.cpp) e restringe o
        sampler — a resposta é sempre um objeto que casa com esquema_de_decisao().
        Funciona inclusive com modelos sem suporte nativo a ferramentas.

        **Este docstring afirmou o contrário do que a medição mostrou, e a afirmação
        era a tese do documento do benchmark.** Ele dizia: "nenhum parser de
        <tool_call> envolvido, então o modo de falha 'chamada descartada em silêncio'
        não existe neste caminho". Existe. Não é o parser do backend que descarta — é
        este método, que lia só `content`. O modelo entregava a decisão em
        `message.tool_calls`, e ela ia para o lixo sem nada acusar: 189 das 252 medidas
        do `gpt-oss:20b` na bateria de 02/08, contadas como "não escolheu ferramenta".

        Ausência de parser não é ausência de descarte. O descarte só mudou de dono.
        """
        msgs = mensagens_como_texto(mensagens)
        if ferramentas:
            inserir_protocolo(msgs, protocolo_de_decisao(ferramentas))

        transmitir = self.deve_transmitir(ao_token)
        corpo = self._corpo(msgs, transmitir)
        corpo["format"] = esquema_de_decisao(ferramentas)

        if not transmitir:
            dados = self.transporte.post(self._url(), self._cabecalho(), corpo)
        else:
            # Neste caminho o modelo emite JSON, não prosa: a gramática obriga a saída a
            # casar com `esquema_de_decisao`. Mandar os tokens crus para a tela
            # mostraria `{"acao":"responder","resposta":"O maior…` — pior do que uma
            # tela parada, porque parece defeito. `_ExtratorDeCampo` deixa passar só o
            # conteúdo de `resposta`, já desescapado, e nada antes de saber que a ação
            # é responder (numa chamada de ferramenta ele não emite nada).
            extrator = _ExtratorDeCampo("resposta")
            dados = self._acumular(corpo, lambda d: extrator.alimentar(d, ao_token))

        mensagem = dados.get("message", {}) or {}
        conteudo = mensagem.get("content") or ""
        decisao = ler_decisao(conteudo)
        if decisao is None:
            # NÃO é "só alcançável se o backend ignorar `format`", como esta linha
            # afirmou por um tempo: a bateria de 02/08 mediu 308 ocorrências deste
            # caminho em quatro modelos, todos de raciocínio.
            #
            # A causa da MAIORIA delas era nossa. O modelo entregava a decisão em
            # `message.tool_calls` e deixava `content` vazio; este leitor olhava só
            # `content` e descartava a chamada — 189 das 252 medidas do `gpt-oss:20b`.
            # Antes de degradar para texto, a decisão é resgatada do campo em que ela
            # de fato chegou.
            if (resgate := recuperar_de_tool_calls(mensagem, ferramentas)):
                nome, args = resgate
                return RespostaLLM("", [ChamadaFerramenta(
                    f"gram_{uuid.uuid4().hex[:8]}", nome, args)], dados)
            # O que sobra depois do resgate é o teto de saída consumido pelo
            # raciocínio: no `qwen3.6:27b` e no Nemotron, TODA falha restante tem
            # `saida_tokens` exatamente no teto, com 5 a 7 mil caracteres de
            # `thinking`. Degradar para texto continua certo aqui.
            return RespostaLLM(conteudo, [], dados)
        acao, nome, args = decisao
        if acao == "chamar_ferramenta":
            return RespostaLLM("", [ChamadaFerramenta(
                f"gram_{uuid.uuid4().hex[:8]}", nome, args)], dados)
        return RespostaLLM(args.get("resposta", ""), [], dados)

    # ------------------------------------------------------------------ #
    def _nativo(self, mensagens: list[dict], ferramentas: list[dict],
                ao_token: AoToken = None) -> RespostaLLM:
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

        transmitir = self.deve_transmitir(ao_token)
        corpo = self._corpo(msgs, transmitir)
        if ferramentas:
            corpo["tools"] = [{"type": "function", "function": f} for f in ferramentas]

        # Caminho nativo: o conteúdo já é prosa, então o delta vai direto para a tela.
        dados = (self.transporte.post(self._url(), self._cabecalho(), corpo)
                 if not transmitir else self._acumular(corpo, ao_token))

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
    def _url(self) -> str:
        return f"{self.config.base_url}/api/chat"

    def _cabecalho(self) -> dict:
        return {"Content-Type": "application/json"}

    def _corpo(self, msgs: list[dict], transmitir: bool) -> dict:
        corpo = {
            "model": self.config.modelo,
            "messages": msgs,
            "stream": transmitir,
            "options": opcoes_ollama(self.config),
        }
        if (ka := keep_alive_ollama()) is not None:
            corpo["keep_alive"] = ka
        return corpo

    def _acumular(self, corpo: dict, ao_delta) -> dict:
        """NDJSON do Ollama remontado na forma não-streaming.

        Uma linha por token, cada uma `{"message":{"content":"…"},"done":false}`, e a
        última com `done:true` mais as estatísticas. Os pedaços são acumulados e
        remontados aqui para que todo o resto do código — parser de tool call,
        guardrail, `medidas.py` — não saiba que houve streaming.

        `ao_delta` recebe cada pedaço no instante em que chega. Medido nesta base:
        100% do tempo do turno é geração, e a ida que redige gasta 20 a 36 s. Não há
        o que encurtar; o que dá para mudar é a tela deixar de ficar parada.
        """
        pedacos: list[str] = []
        chamadas_cruas: list[dict] = []
        final: dict = {}
        for linha in self.transporte.linhas(self._url(), self._cabecalho(), corpo):
            try:
                evento = json.loads(linha)
            except json.JSONDecodeError:
                continue            # keep-alive ou lixo de proxy: ignorar é correto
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


# --------------------------------------------------------------------------- #
# conversões compartilhadas com qualquer backend que fale só texto
# --------------------------------------------------------------------------- #
def mensagens_como_texto(mensagens: list[dict]) -> list[dict]:
    """Achata o histórico de ferramenta em texto, para o caminho de gramática.

    No modo gramática não existe papel `tool`: a decisão do assistente vira o JSON
    que ele teria emitido, e o resultado da ferramenta vira uma mensagem de usuário
    prefixada. É o que faz a gramática funcionar com modelos que não têm suporte
    nativo a ferramentas nenhum.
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
    return msgs


def inserir_protocolo(msgs: list[dict], protocolo: str) -> None:
    """O protocolo entra depois do último system inicial, antes da conversa."""
    pos = 0
    while pos < len(msgs) and msgs[pos]["role"] == "system":
        pos += 1
    msgs.insert(pos, {"role": "system", "content": protocolo})
