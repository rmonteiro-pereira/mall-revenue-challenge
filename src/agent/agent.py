"""Orquestração: as três camadas anti-alucinação montadas.

  camada 1  prompt de sistema + detector de escopo   (policy.py)
  camada 2  ressalva dentro do payload da ferramenta (tools.py)
  camada 3  verificador de proveniência numérica     (guardrail.py)

O caminho online usa o LLM com chamada de ferramenta. O offline dispensa LLM e rede.
Os dois passam pela camada 3 — inclusive o offline, que por construção deveria sempre
passar; se um dia não passar, é bug de template e o teste pega.
"""

from __future__ import annotations

import json
import os

from . import offline, tools
from .guardrail import (RESPOSTA_DEGRADADA, Veredito, VerificadorProveniencia,
                        instrucao_de_correcao)
from .llm import ClienteLLM, SemCredencial
from .loader import Repositorio
from .policy import PROMPT_SISTEMA, detectar_recusa
from .tipos import Passo, Turno

MAX_ITERACOES = 6
MAX_TENTATIVAS_GUARDRAIL = 2

# Frase plantada para a demo: números que nenhuma ferramenta devolveu.
VIOLACAO_PLANTADA = (
    "\n\nComplementando: o Natal sozinho responde por 41,3% do resultado do ano, e a "
    "projeção de dezembro chega a R$ 2.847,55 por m²."
)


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
                  injetar_violacao: bool = False) -> Turno:
        if self.modo == "offline":
            turno = offline.responder(self.repo, pergunta)
        else:
            turno = self._responder_online(pergunta, historico or [], injetar_violacao)
            injetar_violacao = False   # já aplicado dentro do laço

        if injetar_violacao:
            turno.resposta += VIOLACAO_PLANTADA

        if turno.veredito is None:
            turno.veredito = self.verificador.verificar(
                turno.resposta, [p.saida for p in turno.passos], pergunta)
        return turno

    # ------------------------------------------------------------------ #
    def _responder_online(self, pergunta: str, historico: list[dict],
                          injetar_violacao: bool) -> Turno:
        assert self.cliente is not None
        passos: list[Passo] = []
        mensagens: list[dict] = [{"role": "system", "content": PROMPT_SISTEMA}]
        mensagens += historico

        recusa = detectar_recusa(pergunta)
        if recusa is not None:
            # Pré-carrega o model card: fundamenta a recusa e libera seus números.
            saida = tools.executar(self.repo, "get_model_card", {})
            passos.append(Passo("get_model_card", {}, saida))
            mensagens.append({
                "role": "system",
                "content": (
                    f"ALERTA DE ESCOPO (detector determinístico, categoria "
                    f"'{recusa.categoria}'). A pergunta seguinte cai numa armadilha "
                    f"conhecida desta base.\nMotivo: {recusa.motivo}\nOfereça no lugar: "
                    f"{recusa.alternativa}\nRecuse com suas palavras, explicando o motivo "
                    f"estatístico. Não produza o número pedido.\n\n"
                    f"Model card:\n{json.dumps(saida, ensure_ascii=False)}"
                ),
            })

        mensagens.append({"role": "user", "content": pergunta})

        bloqueios: list[dict] = []
        tentativas = 1
        for _ in range(MAX_ITERACOES):
            try:
                resp = self.cliente.conversar(mensagens, tools.ESPECIFICACOES)
            except Exception as e:
                return Turno(pergunta, f"Falha ao falar com o modelo: {e}", passos,
                             "online", erro=str(e),
                             recusa=recusa.categoria if recusa else None)

            if resp.quer_ferramenta:
                mensagens.append({"role": "assistant", "content": resp.texto,
                                  "tool_calls": resp.chamadas})
                for chamada in resp.chamadas:
                    saida = tools.executar(self.repo, chamada.nome, chamada.argumentos)
                    passos.append(Passo(chamada.nome, chamada.argumentos, saida))
                    mensagens.append({
                        "role": "tool", "tool_call_id": chamada.id, "name": chamada.nome,
                        "content": json.dumps(saida, ensure_ascii=False),
                    })
                continue

            texto = resp.texto or ""
            if injetar_violacao:
                texto += VIOLACAO_PLANTADA
                injetar_violacao = False

            veredito = self.verificador.verificar(
                texto, [p.saida for p in passos], pergunta)
            if veredito.ok:
                return Turno(pergunta, texto, passos, "online", veredito,
                             recusa.categoria if recusa else None, tentativas,
                             bloqueios=bloqueios)

            bloqueios.append({
                "tentativa": tentativas,
                "orfaos": [o.texto for o in veredito.orfaos],
                "resposta_reprovada": texto,
            })
            if tentativas >= MAX_TENTATIVAS_GUARDRAIL:
                return Turno(pergunta, RESPOSTA_DEGRADADA, passos, "online", veredito,
                             recusa.categoria if recusa else None, tentativas,
                             bloqueios=bloqueios)

            tentativas += 1
            mensagens.append({"role": "assistant", "content": texto})
            mensagens.append({"role": "user", "content": instrucao_de_correcao(veredito)})

        return Turno(pergunta,
                     "Não converei para uma resposta dentro do limite de iterações.",
                     passos, "online", erro="max_iteracoes",
                     recusa=recusa.categoria if recusa else None, tentativas=tentativas)


def resumo_veredito(v: Veredito | None) -> str:
    """Linha curta para o painel/CLI."""
    if v is None:
        return "guardrail: não executado"
    marca = "OK" if v.ok else "BLOQUEADO"
    return f"guardrail: {marca} — {v.mensagem}"
