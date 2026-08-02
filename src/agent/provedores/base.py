"""A superfície mínima que o agente usa de um provedor de LLM.

O agente conversa com ISTO. Ele não sabe se do outro lado há um Ollama no localhost,
a OpenAI, o OpenRouter ou o /v1/messages da Anthropic — e essa ignorância é o ponto:
enquanto o cliente era uma classe de 356 linhas com um `if provedor ==` no topo e
todos os backends dentro, acrescentar um provedor era editar o meio do arquivo que
já atendia os outros três.

O formato interno de mensagem (estilo OpenAI, convertido na borda de cada adaptador):

    {"role": "system"|"user"|"assistant"|"tool", "content": str,
     "tool_calls": [ChamadaFerramenta], "tool_call_id": str, "name": str}
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Callable, Iterator, Protocol

from ..contratos import Capacidades, ModoNaoSuportado, RespostaLLM


class Transporte(Protocol):
    """O que um provedor precisa para falar com a rede — e só isso.

    Existe como protocolo, e não como a classe concreta, porque é o ponto de costura
    dos testes: a suíte inteira dubla o transporte e verifica a FORMA DO CORPO que
    cada dialeto montaria, que é onde mora o erro silencioso. Um adaptador que
    instanciasse `httpx.Client` sozinho seria intestável sem rede.
    """

    def post(self, url: str, headers: dict, corpo: dict) -> dict: ...

    def linhas(self, url: str, headers: dict, corpo: dict) -> Iterator[str]: ...


AoToken = Callable[[str], None] | None


class Provedor(ABC):
    """Um backend de LLM, adaptado ao formato interno do agente."""

    #: nome da família, para diagnóstico e para o registro
    familia: str = "?"
    #: o que este adaptador sabe fazer — declarado, nunca descoberto por 400
    CAPACIDADES: Capacidades = Capacidades(familia="?")

    def __init__(self, config: Any, transporte: Transporte) -> None:
        self.config = config
        self.transporte = transporte

    @property
    def capacidades(self) -> Capacidades:
        return self.CAPACIDADES

    # ------------------------------------------------------------------ #
    @abstractmethod
    def conversar(self, mensagens: list[dict], ferramentas: list[dict],
                  ao_token: AoToken = None) -> RespostaLLM:
        """Uma ida ao modelo. `ao_token` recebe cada pedaço de texto ao ser gerado.

        `ao_token` é **opcional e sem efeito no resultado**: quem chama sem ele
        recebe o caminho não-streaming. Provedor cujo `capacidades.streaming` é
        falso ignora o gancho e responde em bloco — a resposta é a mesma, o que
        muda é a tela ficar parada durante os 20 a 36 s medidos de geração.
        """

    # ------------------------------------------------------------------ #
    def exigir_modo(self, modo: str) -> str:
        """Recusa cedo, com mensagem que diz o que fazer.

        A alternativa era descobrir em tempo de execução: `response_format` não
        suportado volta 400 com um corpo que varia por gateway, e no meio de uma
        bateria de benchmark isso vira uma linha de erro indistinguível de falha do
        modelo. `roster_api.suporta_response_format` já modelava a mesma coisa por
        modelo; aqui é por adaptador.
        """
        if self.capacidades.suporta(modo):
            return modo
        raise ModoNaoSuportado(
            f"o provedor '{self.familia}' não implementa o modo de tool calling "
            f"'{modo}'. Modos disponíveis neste backend: "
            f"{', '.join(self.capacidades.modos)}. Escolha com OFL_TOOL_CALLING."
        )

    def deve_transmitir(self, ao_token: AoToken) -> bool:
        return ao_token is not None and self.capacidades.streaming
