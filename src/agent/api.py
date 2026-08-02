"""Gateway HTTP do agente, e servidor do SPA já construído.

    uv run --no-sync python -m src.agent.api          # http://127.0.0.1:8000

Um processo, uma porta: o FastAPI serve `web/dist/` como estático e expõe o que a
tela precisa em `/api`. Não há segundo servidor — a demo roda num notebook, e dois
processos é uma coisa a mais para dar errado na frente de uma banca.

ESTE ARQUIVO NÃO TEM LÓGICA DE AGENTE. Ele monta um `Agente`, chama `responder()` e
serializa o `Turno`. Toda a decisão — escolher ferramenta, verificar proveniência,
recusar fora de escopo — continua onde sempre esteve. A tela é uma view.

O que ele adiciona é a única coisa que a camada HTTP deve: **nenhuma exceção vira
stack trace na tela**. Cada falha conhecida tem `codigo`, título e o que fazer, em
português. Ver `_TRADUCAO_ERROS`.
"""

from __future__ import annotations

import json
import queue
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.agent import tools
from src.agent.agent import Agente
from src.agent.cli import ROTEIRO
from src.agent.loader import ArtefatoAusente, Repositorio

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "web" / "dist"

app = FastAPI(title="Agente do Shopping — agente", docs_url="/api/docs", redoc_url=None)


# --------------------------------------------------------------------------- #
# Erros: o requisito 1 da tela é nunca mostrar stack trace.
# --------------------------------------------------------------------------- #
class ErroAmigavel(Exception):
    """Falha já traduzida para algo que cabe na tela."""

    def __init__(self, codigo: str, titulo: str, detalhe: str, comofazer: str,
                 status: int = 500) -> None:
        super().__init__(titulo)
        self.codigo = codigo
        self.titulo = titulo
        self.detalhe = detalhe
        self.comofazer = comofazer
        self.status = status

    def payload(self) -> dict[str, str]:
        return {"codigo": self.codigo, "titulo": self.titulo,
                "detalhe": self.detalhe, "comofazer": self.comofazer}


# Assinatura na exceção -> como explicar. A ordem importa: a primeira que casar vence.
_TRADUCAO_ERROS: list[tuple[tuple[str, ...], dict[str, str]]] = [
    (("connection refused", "connectionerror", "max retries", "failed to establish",
      "cannot connect", "connecterror", "10061"), {
        "codigo": "ollama_fora",
        "titulo": "O modelo local não está no ar",
        "detalhe": "Não consegui falar com o Ollama em localhost. Ele é o backend padrão "
                   "e nada além dele é necessário — não há chave de API envolvida.",
        "comofazer": "Rode `ollama serve` noutro terminal (e `ollama pull qwen3.5:9b` na "
                     "primeira vez). Ou use o modo **offline**, que responde pelas mesmas "
                     "ferramentas sem modelo nenhum.",
    }),
    (("api key", "api_key", "unauthorized", "401", "authentication"), {
        "codigo": "chave_ausente",
        "titulo": "Falta a chave da API escolhida",
        "detalhe": "O modo online foi apontado para um provedor externo que exige chave, "
                   "e ela não está no ambiente.",
        "comofazer": "A demo não precisa disso: volte para **auto** ou **offline**. "
                     "Chave só é necessária se você quiser trocar o modelo local por uma "
                     "API externa.",
    }),
    (("timeout", "timed out", "read timeout"), {
        "codigo": "modelo_lento",
        "titulo": "O modelo demorou demais para responder",
        "detalhe": "A chamada ao modelo local estourou o tempo. Costuma ser a primeira "
                   "pergunta depois de subir o Ollama, quando o modelo ainda está "
                   "carregando na memória.",
        "comofazer": "Tente de novo — a segunda costuma ser rápida. Se persistir, use o "
                     "modo **offline**.",
    }),
]


def _traduzir(exc: Exception) -> ErroAmigavel:
    """Converte qualquer exceção numa explicação. Nunca devolve stack trace."""
    if isinstance(exc, ErroAmigavel):
        return exc
    if isinstance(exc, ArtefatoAusente):
        return ErroAmigavel(
            "dados_ausentes",
            "Os dados da análise não estão presentes",
            f"{exc}",
            "Rode `make all` para gerar `data/processed/` e `reports/`. Ou marque "
            "**Forçar fixtures** para usar os dados de exemplo que acompanham o agente.",
            status=503,
        )

    assinatura = f"{type(exc).__name__}: {exc}".lower()
    for chaves, texto in _TRADUCAO_ERROS:
        if any(k in assinatura for k in chaves):
            return ErroAmigavel(status=503, **texto)

    # Desconhecido: ainda assim sem stack trace. O tipo da exceção vai junto porque
    # é o que permite abrir uma issue útil, mas não vai o traceback.
    return ErroAmigavel(
        "falha_inesperada",
        "Algo falhou de um jeito que eu não previ",
        f"{type(exc).__name__}: {exc}",
        "O modo **offline** não depende de rede nem de modelo e costuma continuar "
        "funcionando. Se isto se repetir, vale registrar com a mensagem acima.",
    )


@app.exception_handler(Exception)
async def _sem_stack_trace(_request, exc: Exception) -> JSONResponse:
    """Rede de segurança: nem uma exceção não prevista escapa como HTML de traceback."""
    erro = _traduzir(exc)
    return JSONResponse(status_code=erro.status, content={"erro": erro.payload()})


# --------------------------------------------------------------------------- #
# Serialização do Turno
# --------------------------------------------------------------------------- #
def _serializar_passo(p: Any) -> dict[str, Any]:
    return {
        "ferramenta": p.ferramenta,
        "argumentos": {k: v for k, v in p.argumentos.items() if v is not None},
        "houve_erro": p.houve_erro,
        "erro": p.saida.get("erro"),
        "resultado": p.saida.get("resultado", {}),
        "ressalvas": list(p.ressalvas),
    }


def _serializar_turno(t: Any) -> dict[str, Any]:
    v = t.veredito
    veredito = None
    if v is not None:
        veredito = {
            "ok": bool(v.ok),
            "mensagem": v.mensagem,
            "orfaos": [o.texto for o in v.orfaos],
            "numerais_conferidos": len(v.conferidos),
        }
    return {
        "pergunta": t.pergunta,
        "resposta": t.resposta,
        "modo": t.modo,
        "recusa": t.recusa,
        "tentativas": t.tentativas,
        "erro": t.erro,
        "segundos": t.segundos,
        "passos": [_serializar_passo(p) for p in t.passos],
        "veredito": veredito,
        # A mesma resposta separada em pesos, para a tela dar hierarquia sem reparsear
        # markdown. `resposta` acima continua sendo o texto inteiro — nada vive só aqui.
        "apresentacao": t.apresentacao.como_json() if t.apresentacao is not None else None,
        # Onde o tempo foi. Sem isto, "demorou 40s" é uma reclamação; com isto, é um
        # diagnóstico — e foi assim que se descobriu que 100% do tempo é geração.
        "marcos": list(t.marcos),
        # A evidência de que a camada 3 trabalhou: respostas que o guardrail
        # reprovou antes da final. Sem isto, uma violação plantada terminaria
        # num painel verde, sem vestígio.
        "bloqueios": [
            {"orfaos": list(b.get("orfaos", [])), "tentativa": b.get("tentativa")}
            for b in t.bloqueios
        ],
    }


# --------------------------------------------------------------------------- #
def _montar_agente(modo: str, forcar_fixture: bool) -> Agente:
    repo = Repositorio(forcar_fixture=forcar_fixture)
    _ = repo.fato  # força o carregamento agora, para o erro sair traduzido
    return Agente(repo=repo, modo=modo)


class Pergunta(BaseModel):
    pergunta: str = Field(min_length=1, max_length=2000)
    modo: str = "auto"
    forcar_fixture: bool = False
    violacao: bool = False


@app.get("/api/estado")
def estado(modo: str = "auto", forcar_fixture: bool = False) -> dict[str, Any]:
    """Tudo que a tela precisa para se desenhar antes da primeira pergunta."""
    try:
        agente = _montar_agente(modo, forcar_fixture)
    except Exception as exc:
        erro = _traduzir(exc)
        return {"ok": False, "erro": erro.payload(),
                "roteiro": [{"rotulo": r, "pergunta": p} for r, p in ROTEIRO]}

    proc = agente.repo.procedencia
    return {
        "ok": True,
        "modo_ativo": agente.descricao_modo,
        "aviso_modo": getattr(agente, "aviso_modo", None),
        "origem_dados": proc.resumo()["origem"],
        "aviso_dados": proc.aviso,
        "avisos_integridade": list(agente.repo.avisos_integridade),
        # O que vale antes de qualquer pergunta. A tela mostra isto UMA vez, no topo, em
        # vez de deixar cada resposta repetir — era o que afogava o número perguntado.
        "ressalvas_sessao": tools.ressalvas_de_sessao(agente.repo),
        "roteiro": [{"rotulo": r, "pergunta": p} for r, p in ROTEIRO],
        "ferramentas": [
            {"nome": "query_data", "o_que_faz": "descritivas sobre o observado"},
            {"nome": "forecast_sales", "o_que_faz": "projeção pelo modelo sazonal congelado"},
            {"nome": "scenario_impact", "o_que_faz": "cenário pela elasticidade fluxo→vendas"},
            {"nome": "event_effect", "o_que_faz": "efeito do mês, com a ressalva de confundimento"},
            {"nome": "get_model_card", "o_que_faz": "o que pode e o que NÃO pode ser afirmado"},
        ],
    }


@app.post("/api/perguntar")
def perguntar(req: Pergunta) -> dict[str, Any]:
    inicio = time.perf_counter()
    agente = _montar_agente(req.modo, req.forcar_fixture)
    turno = agente.responder(req.pergunta, injetar_violacao=req.violacao)
    dados = _serializar_turno(turno)
    if dados["segundos"] is None:
        dados["segundos"] = round(time.perf_counter() - inicio, 2)
    return {"ok": True, "turno": dados}


@app.post("/api/perguntar/stream")
def perguntar_em_stream(req: Pergunta) -> StreamingResponse:
    """O mesmo turno, com os marcos chegando enquanto o modelo ainda escreve.

    Medido em 01/08 sobre `qwen3.6:27b`: 30 a 50 segundos por pergunta, **todo** em
    geração — as ferramentas somam 0,05s e o guardrail não mandou refazer nenhuma vez.
    Não há laço a enxugar; o que dá para consertar é a tela ficar muda durante isso.

    O que este endpoint NÃO é: streaming de token. `ClienteLLM` fixa `stream: False`
    nos quatro backends, e `llm.py` é arquivo declarado de outra lane nesta run — a
    mudança está registrada na FILA-HUMANA em vez de feita por cima. O que ele entrega
    é o progresso REAL do turno, que substitui a rotação de frases num timer que a tela
    fazia antes: aquilo parecia progresso e não sabia de nada.

    Server-Sent Events porque é unidirecional, sobrevive a proxy e não precisa de
    biblioteca no cliente — `EventSource` é do navegador. WebSocket seria outra peça
    para dar errado na frente de uma banca.
    """
    fila: queue.Queue = queue.Queue()
    FIM = object()

    def trabalhar() -> None:
        inicio = time.perf_counter()
        try:
            agente = _montar_agente(req.modo, req.forcar_fixture)
            turno = agente.responder(req.pergunta, injetar_violacao=req.violacao,
                                     ao_progredir=fila.put)
            dados = _serializar_turno(turno)
            if dados["segundos"] is None:
                dados["segundos"] = round(time.perf_counter() - inicio, 2)
            fila.put({"evento": "turno", "turno": dados})
        except Exception as exc:
            # Mesma tradução do caminho síncrono: nem aqui vaza stack trace.
            fila.put({"evento": "erro", "erro": _traduzir(exc).payload()})
        finally:
            fila.put(FIM)

    threading.Thread(target=trabalhar, daemon=True).start()

    def eventos():
        while True:
            item = fila.get()
            if item is FIM:
                return
            yield f"data: {json.dumps(item, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(
        eventos(),
        media_type="text/event-stream",
        # Sem isto o buffer de um proxy segura os marcos e devolve tudo junto no fim —
        # que é exatamente a tela muda que este endpoint existe para acabar.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/saude")
def saude() -> dict[str, Any]:
    return {"ok": True, "spa_construido": DIST.is_dir()}


# --------------------------------------------------------------------------- #
# O SPA construído. Montado por último para não sombrear /api.
# --------------------------------------------------------------------------- #
if DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{caminho:path}")
    def spa(caminho: str) -> FileResponse:
        alvo = DIST / caminho
        if caminho and alvo.is_file():
            return FileResponse(alvo)
        return FileResponse(DIST / "index.html")
else:
    @app.get("/")
    def sem_spa() -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"erro": ErroAmigavel(
                "spa_nao_construido",
                "O front-end ainda não foi construído",
                f"Não encontrei {DIST.relative_to(ROOT)}. A API está no ar, mas não há "
                "tela para servir.",
                "Rode `make demo`, que instala as dependências, constrói o SPA e sobe "
                "este servidor num comando só.",
            ).payload()},
        )


def main() -> int:
    import uvicorn

    if not DIST.is_dir():
        print(f"aviso: {DIST} não existe — a API sobe, mas sem tela.")
        print("       use `make demo` para construir o SPA antes de subir.")
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
