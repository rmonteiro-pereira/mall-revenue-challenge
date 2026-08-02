"""HTTP e nada mais: um POST que devolve dict, e um POST que devolve linhas.

Separar isto dos adaptadores foi o que permitiu ter três provedores sem três cópias
do tratamento de 401. Também é o ponto onde o streaming deixou de ser exclusividade
do Ollama: o transporte entrega **linhas cruas**, e cada adaptador sabe se elas são
NDJSON (Ollama) ou SSE (OpenAI-compatível). Streaming é assunto de transporte; o
formato de cada linha é assunto do dialeto.
"""

from __future__ import annotations

import json
import os
from typing import Iterator

import httpx

from ..contratos import Config, SemCredencial

TIMEOUT = float(os.getenv("LLM_TIMEOUT", "180"))

# Onde procurar a chave de cada provedor, para a mensagem de erro apontar a variável
# certa. É preenchido pelo registro (`provedores/__init__.py`) e lido só aqui.
CHAVES_CONHECIDAS: dict[str, str] = {}


class TransporteHTTP:
    """POST com a tradução de erro que o resto do agente espera."""

    def __init__(self, config: Config) -> None:
        self.config = config

    # ------------------------------------------------------------------ #
    def post(self, url: str, headers: dict, corpo: dict) -> dict:
        with httpx.Client(timeout=TIMEOUT) as c:
            r = c.post(url, headers=headers, json=corpo)
        if r.status_code >= 400:
            self.levantar(r.status_code, r.text)
        return r.json()

    def linhas(self, url: str, headers: dict, corpo: dict) -> Iterator[str]:
        """Itera as linhas não vazias da resposta, com `stream` ligado.

        O erro é lido ANTES de começar a iterar: um 401 no streaming chegava como
        iterador vazio, e o agente interpretava "o modelo não disse nada" em vez de
        "a credencial não serve" — o mesmo defeito de CONTRATO-ISSUES #25, na outra
        porta.
        """
        with httpx.Client(timeout=TIMEOUT) as c:
            with c.stream("POST", url, headers=headers, json=corpo) as r:
                if r.status_code >= 400:
                    r.read()
                    self.levantar(r.status_code, r.text)
                for linha in r.iter_lines():
                    if linha.strip():
                        yield linha

    # ------------------------------------------------------------------ #
    def levantar(self, status: int, texto: str) -> None:
        if status in (401, 403):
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
                f"{self.config.descricao} recusou a credencial (HTTP {status}). "
                f"A chave em {CHAVES_CONHECIDAS.get(self.config.provedor, 'LLM_API_KEY')} "
                "existe mas não é aceita — expirada, revogada ou de outro projeto. "
                "O agente segue no modo offline (ferramentas determinísticas, sem LLM)."
            )
        raise RuntimeError(f"{self.config.descricao} respondeu {status}: {texto[:400]}")


def eventos_sse(linhas: Iterator[str]) -> Iterator[dict]:
    """Traduz linhas `data: {...}` em dicts, parando no `[DONE]`.

    Linha que não é JSON é ignorada — comentário de keep-alive (`: ping`) e lixo de
    proxy são normais num SSE longo, e derrubar o turno por causa deles seria trocar
    uma resposta por uma exceção.
    """
    for linha in linhas:
        if not linha.startswith("data:"):
            continue
        carga = linha[5:].strip()
        if carga == "[DONE]":
            return
        try:
            yield json.loads(carga)
        except json.JSONDecodeError:
            continue
