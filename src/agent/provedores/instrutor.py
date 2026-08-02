"""Terceiro modo de tool calling: `instructor`, com validação pydantic e refação.

Os três modos resolvem o MESMO problema — "o modelo tem que produzir uma decisão
bem-formada" — e resolvem por caminhos diferentes o bastante para valer a pena
compará-los. É por isso que existe um terceiro e não uma troca:

  gramatica    O sampler é restringido pelo JSON Schema. Saída malformada é
               **impossível de amostrar**. Custo: precisa de backend que compile
               schema em gramática (Ollama/llama.cpp) ou que ofereça structured
               outputs (`response_format`).
  nativo       O parser de tool calling do backend. Custo: o modo de falha do
               Ollama #16383 — chamada descartada em silêncio.
  instructor   A saída é validada contra um `BaseModel`, e o **erro de validação
               volta como mensagem** para o modelo tentar de novo. Não impede a
               forma errada; conserta. Custo: uma ida a mais ao modelo quando erra,
               e — o que interessa medir — só funciona se o modelo souber ler a
               reclamação e corrigir.

A diferença que faz o terceiro valer a coluna no benchmark: o validador aqui olha
o que a gramática NÃO olha. A gramática garante que `mes` é inteiro; o
`ModeloDeArgumentos` garante que ele está em 1..24, porque GBNF não expressa faixa
(ver `esquemas._argumentos_fechados`). O modo instructor é o único dos três em que
"argumento fora da faixa" é corrigido antes de a ferramenta ver.

**O que este caminho NÃO usa**, e é uma quebra de simetria consciente: o
`Transporte` do projeto. O instructor fala pelo SDK da OpenAI, que abre a própria
conexão. A consequência prática é que a tradução de 401 não passa por
`TransporteHTTP.levantar`, então ela é refeita aqui — sem isso, chave inválida neste
modo voltaria como exceção do SDK e o agente não degradaria para offline.
"""

from __future__ import annotations

import os
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, model_validator

from ..contratos import ChamadaFerramenta, RespostaLLM, SemCredencial
from .ollama import inserir_protocolo, mensagens_como_texto

# `JSON` manda `response_format: {"type": "json_object"}` e o schema no prompt;
# `JSON_SCHEMA` manda o schema no `response_format`. O padrão é JSON porque é o que
# TODO endpoint OpenAI-compatível aceita, inclusive o /v1 do Ollama e gateways
# antigos — e o ponto deste modo é a validação com refação, não a restrição do
# sampler, que já é o modo `gramatica`. Quem tem backend com structured outputs
# ganha os dois trocando esta variável.
MODO_INSTRUCTOR_PADRAO = "JSON"
MAX_REFACOES = 2


def modelo_de_decisao(ferramentas: list[dict],
                      modelos: dict[str, type[BaseModel]]) -> type[BaseModel]:
    """O `response_model` do instructor: a decisão como modelo validado.

    Um modelo achatado com um validador, e não uma união de um modelo por
    ferramenta, por um motivo prático: a mensagem de erro de uma união em pydantic
    lista o motivo de CADA ramo ter falhado, e é ela que volta para o modelo tentar
    de novo. "5 erros, um por ferramenta" é pior instrução do que "a ferramenta
    'query_dados' não existe; use uma de: query_data, forecast_sales, ...".
    """
    nomes = tuple(f["name"] for f in ferramentas)

    class Decisao(BaseModel):
        """Chamar UMA ferramenta, ou responder ao usuário."""

        acao: Literal["chamar_ferramenta", "responder"]
        ferramenta: str | None = Field(
            default=None, description=f"obrigatório se acao=chamar_ferramenta; um de: "
                                      f"{', '.join(nomes) or '(nenhuma)'}")
        argumentos: dict[str, Any] | None = Field(
            default=None, description="argumentos da ferramenta, conforme o schema dela")
        resposta: str | None = Field(
            default=None, description="obrigatório se acao=responder: o texto ao usuário")

        @model_validator(mode="after")
        def _coerente(self):
            if self.acao == "responder":
                if not (self.resposta or "").strip():
                    raise ValueError(
                        "acao='responder' exige o campo 'resposta' com o texto final.")
                return self
            if self.ferramenta not in nomes:
                raise ValueError(
                    f"ferramenta {self.ferramenta!r} não existe. Use exatamente uma de: "
                    f"{', '.join(nomes)}.")
            modelo = modelos.get(self.ferramenta)
            if modelo is not None:
                try:
                    # Valida E normaliza: o que volta é o dict que a ferramenta aceita,
                    # já sem as chaves nulas que o modelo gosta de inventar.
                    limpo = modelo.model_validate(self.argumentos or {})
                except ValidationError as e:
                    raise ValueError(
                        f"argumentos inválidos para {self.ferramenta}: {e}") from e
                object.__setattr__(self, "argumentos",
                                   limpo.model_dump(exclude_none=True))
            return self

    return Decisao


def conversar_com_instructor(provedor, mensagens: list[dict],
                             ferramentas: list[dict]) -> RespostaLLM:
    """Uma ida ao modelo pelo instructor, sobre qualquer endpoint OpenAI-compatível."""
    try:
        import instructor
        from openai import APIStatusError, AuthenticationError, OpenAI
    except ImportError as e:                                  # pragma: no cover
        raise RuntimeError(
            "o modo de tool calling 'instructor' precisa dos pacotes `instructor` e "
            "`openai`, que são do extra `agent`: `uv sync --extra agent`. Os modos "
            "'gramatica' e 'nativo' não dependem deles."
        ) from e

    from ..tools import MODELOS_DE_ARGUMENTOS

    cfg = provedor.config
    Decisao = modelo_de_decisao(ferramentas, MODELOS_DE_ARGUMENTOS)

    msgs = mensagens_como_texto(mensagens)
    if ferramentas:
        from .esquemas import protocolo_de_decisao
        inserir_protocolo(msgs, protocolo_de_decisao(ferramentas))

    nome_do_modo = os.getenv("OFL_INSTRUCTOR_MODE", MODO_INSTRUCTOR_PADRAO).strip().upper()
    modo = getattr(instructor.Mode, nome_do_modo, instructor.Mode.JSON)
    # O provedor diz qual é a porta OpenAI-compatível dele. Para o adaptador
    # `openai` é a própria `base_url`; para o Ollama é ela mais `/v1`.
    base_url = getattr(provedor, "base_url_openai", cfg.base_url)
    cliente = instructor.from_openai(
        OpenAI(base_url=base_url, api_key=cfg.api_key or "nao-usada"), mode=modo)

    try:
        decisao, bruto = cliente.chat.completions.create_with_completion(
            model=cfg.modelo,
            messages=msgs,
            response_model=Decisao,
            max_retries=MAX_REFACOES,
            temperature=cfg.temperatura,
            max_tokens=cfg.max_tokens,
        )
    except AuthenticationError as e:
        raise SemCredencial(
            f"{cfg.descricao} recusou a credencial. A chave existe mas não é aceita — "
            "expirada, revogada ou de outro projeto. O agente segue no modo offline "
            "(ferramentas determinísticas, sem LLM)."
        ) from e
    except APIStatusError as e:
        if e.status_code in (401, 403):
            raise SemCredencial(
                f"{cfg.descricao} recusou a credencial (HTTP {e.status_code}). O agente "
                "segue no modo offline (ferramentas determinísticas, sem LLM)."
            ) from e
        raise RuntimeError(f"{cfg.descricao} respondeu {e.status_code}") from e

    cru = bruto.model_dump() if hasattr(bruto, "model_dump") else {}
    if decisao.acao == "chamar_ferramenta":
        import uuid
        return RespostaLLM("", [ChamadaFerramenta(
            f"inst_{uuid.uuid4().hex[:8]}", str(decisao.ferramenta),
            dict(decisao.argumentos or {}))], cru)
    return RespostaLLM(decisao.resposta or "", [], cru)
