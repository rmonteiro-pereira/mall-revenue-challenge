"""Orquestração: as três camadas anti-alucinação montadas.

  camada 1  prompt de sistema + detector de escopo   (policy.py)
  camada 2  ressalva dentro do payload da ferramenta (tools.py)
  camada 3  verificador de proveniência numérica     (guardrail.py)

O caminho online usa o LLM com chamada de ferramenta, e o laço dele mora em
`grafo.py` — cinco nós de LangGraph, com o verificador de proveniência como um NÓ e
a refação do guardrail como aresta de volta. O offline dispensa LLM, rede e grafo:
ele é regex e ferramenta, e não deve depender do orquestrador para nada.

Os dois passam pela camada 3 — inclusive o offline, que por construção deveria sempre
passar; se um dia não passar, é bug de template e o teste pega.
"""

from __future__ import annotations

import os
import time
from typing import Any, Callable

from . import grafo, offline
from .grafo import MAX_ITERACOES, MAX_TENTATIVAS_GUARDRAIL, VIOLACAO_PLANTADA
from .guardrail import Veredito, VerificadorProveniencia
from .llm import ClienteLLM, SemCredencial
from .loader import Repositorio
from .contratos import Turno

__all__ = ["Agente", "MAX_ITERACOES", "MAX_TENTATIVAS_GUARDRAIL", "Progresso",
           "VIOLACAO_PLANTADA", "resumo_veredito"]

# Assinatura do gancho de progresso. Recebe um dict JSON-serializável e não devolve
# nada; exceção dentro dele nunca derruba o turno (ver `_Progresso.emitir`).
Progresso = Callable[[dict[str, Any]], None]


class _Progresso:
    """Emissor de marcos do turno. Existe porque a tela mentia.

    A demo em React girava três frases de etapa a cada 2,5s enquanto esperava. Era
    honesto no visual e falso no conteúdo: nada ali sabia se o modelo já tinha
    escolhido a ferramenta ou se o guardrail estava conferindo. Com 30 a 50 segundos
    de espera medidos, uma barra que não sabe de nada é a diferença entre 'está
    trabalhando' e 'travou'.

    Também acumula os marcos no turno (`Turno.marcos`), então quem não consome o
    stream — CLI, testes, o painel de traço — ainda enxerga onde o tempo foi.
    """

    def __init__(self, ao_progredir: Progresso | None) -> None:
        self._ao_progredir = ao_progredir
        self.marcos: list[dict[str, Any]] = []
        self._inicio = time.perf_counter()

    @property
    def tem_ouvinte(self) -> bool:
        """Se ninguém escuta, o cliente NÃO deve ligar `stream`.

        Passar `emitir_token` sempre — mesmo sem ouvinte — fazia `ao_token is not None`
        ser verdade em todo turno, e o backend abria streaming inclusive na variante
        chamada "base". A medição comparava streaming contra streaming e chamava um dos
        dois de baseline.
        """
        return self._ao_progredir is not None

    def emitir_token(self, texto: str) -> None:
        """Pedaço de texto do modelo, ao vivo. **Não** entra em `marcos`.

        Uma resposta tem centenas de tokens; acumulá-los transformaria o traço do turno
        — que existe para mostrar onde o tempo foi — num despejo do texto que já está na
        resposta. O token é evento de tela, não registro.
        """
        if self._ao_progredir is None:
            return
        try:
            self._ao_progredir({"evento": "token", "texto": texto})
        except Exception:
            self._ao_progredir = None

    def emitir(self, evento: str, **campos: Any) -> None:
        marco = {"evento": evento,
                 "em_segundos": round(time.perf_counter() - self._inicio, 3),
                 **campos}
        self.marcos.append(marco)
        if self._ao_progredir is None:
            return
        try:
            self._ao_progredir(marco)
        except Exception:
            # Um consumidor quebrado (socket fechado, cliente que saiu) não pode
            # derrubar a resposta que já está sendo computada.
            self._ao_progredir = None


class Agente:
    """Ponto de entrada único. `modo` em {'auto', 'online', 'offline'}."""

    def __init__(self, repo: Repositorio | None = None, modo: str = "auto",
                 cliente: ClienteLLM | None = None) -> None:
        self.repo = repo or Repositorio()
        self.verificador = VerificadorProveniencia()
        self.cliente: ClienteLLM | None = cliente
        # Preenchido quando um backend pedido explicitamente (OFL_LLM) degrada
        # para offline por falta de credencial — a interface imprime, não estoura.
        self.aviso_modo: str | None = None
        self.modo = self._resolver_modo(modo, cliente)

    def _resolver_modo(self, modo: str, cliente: ClienteLLM | None) -> str:
        if modo == "offline":
            return "offline"
        if cliente is not None:
            return "online"
        if modo == "online":
            self.cliente = ClienteLLM()          # deixa SemCredencial estourar: foi pedido
            return "online"
        try:
            self.cliente = ClienteLLM()
            return "online"
        except SemCredencial as e:
            if (os.getenv("OFL_LLM") or "").strip():
                self.aviso_modo = str(e)
            return "offline"

    @property
    def descricao_modo(self) -> str:
        if self.modo == "offline":
            return "offline (ferramentas determinísticas, sem LLM e sem rede)"
        return f"online ({self.cliente.config.descricao})"

    # ------------------------------------------------------------------ #
    def responder(self, pergunta: str, historico: list[dict] | None = None,
                  injetar_violacao: bool = False,
                  ao_progredir: Progresso | None = None) -> Turno:
        """Responde uma pergunta. `ao_progredir` recebe os marcos, se houver quem ouça.

        O gancho é **opcional e sem efeito colateral**: quem chama sem ele recebe
        exatamente o comportamento anterior, e o `Turno` sai igual. O que ele
        acrescenta é a possibilidade de a tela contar a verdade durante os 30 a 50
        segundos medidos de espera, em vez de girar frases num timer.
        """
        prog = _Progresso(ao_progredir)
        prog.emitir("inicio", modo=self.modo, pergunta=pergunta)

        if self.modo == "offline":
            turno = offline.responder(self.repo, pergunta, prog)
        else:
            turno = self._responder_online(pergunta, historico or [], injetar_violacao,
                                           prog)
            injetar_violacao = False   # já aplicado dentro do laço

        if injetar_violacao:
            turno.resposta += VIOLACAO_PLANTADA

        if turno.veredito is None:
            prog.emitir("verificando_proveniencia")
            if turno.erro:
                # Mensagem de transporte não é afirmação sobre os dados, e conferi-la
                # produzia alarme falso: os dígitos do próprio erro ("respondeu 401",
                # "timeout de 30s") viravam órfãos, e a tela mostrava
                # "guardrail BLOQUEOU … órfãos: ['4','5','401']" logo abaixo do erro.
                # Ao vivo isso lê como o guardrail quebrando. Não há resposta para
                # verificar — dizer isso é mais honesto que reprovar o texto do erro.
                turno.veredito = Veredito(
                    ok=True, mensagem="Turno sem resposta do modelo: nada a conferir.")
            else:
                turno.veredito = self.verificador.verificar(
                    turno.resposta, [p.saida for p in turno.passos], pergunta)

        turno.marcos = prog.marcos
        prog.emitir("fim", ok=bool(turno.veredito and turno.veredito.ok),
                    tentativas=turno.tentativas)
        return turno

    # ------------------------------------------------------------------ #
    def _responder_online(self, pergunta: str, historico: list[dict],
                          injetar_violacao: bool, prog: _Progresso) -> Turno:
        """Roda o turno no grafo. Tudo que era laço agora é aresta.

        O que sobrou aqui é o que o grafo NÃO deve saber: que existe um modo offline
        para o qual degradar quando a credencial se revela inválida no meio do turno.
        O grafo marca `degradou`; quem sabe o que fazer com isso é o agente, porque é
        ele quem tem os dois caminhos.
        """
        assert self.cliente is not None
        estado = grafo.rodar(
            grafo.estado_inicial(pergunta, historico, injetar_violacao),
            grafo.Dependencias(cliente=self.cliente, repo=self.repo,
                               verificador=self.verificador, progresso=prog),
        )
        if estado.degradou:
            self.aviso_modo = estado.erro
            self.modo = "offline"      # não readquire validade no turno seguinte
            self.cliente = None
            return offline.responder(self.repo, pergunta, prog)
        return grafo.turno_do_estado(estado)


def resumo_veredito(v: Veredito | None) -> str:
    """Linha curta para o painel/CLI."""
    if v is None:
        return "guardrail: não executado"
    marca = "OK" if v.ok else "BLOQUEADO"
    return f"guardrail: {marca} — {v.mensagem}"
