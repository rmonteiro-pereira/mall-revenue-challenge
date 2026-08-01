"""Mede o HARNESS, não o modelo.

    uv run --no-sync python scripts/medir_harness.py --variantes base,stream

O benchmark da D3 (`docs/BENCHMARK-ROSTER.md`) mediu 4 modelos contra um harness fixo.
Este script faz o contrário: fixa o modelo e varia o harness, porque a medição anterior
já disse onde está o tempo — **100% em geração**, exatamente 2 idas ao modelo por turno,
ferramentas a 0,00s e zero refações do guardrail. Não há orquestração a otimizar; a
alavanca é gerar menos ou gerar mais curto.

O que ele reporta por variante, sobre as 5 perguntas do roteiro:

  total       segundos do turno inteiro
  ida1/ida2   quanto cada chamada ao modelo custou
  entrada     caracteres enviados ao modelo (prompt + schemas + histórico), por ida
  saida       caracteres gerados, por ida
  1o token    quando a tela deixaria de estar parada
  ok          o guardrail aprovou

Regras de medição, porque sem elas o número não vale:

- **Aquecimento obrigatório.** Uma medição minha deu 64 s no que o benchmark reporta
  como p50 de 12,4 s; a diferença era modelo frio. O primeiro turno é descartado.
- **Repetições**, e reporta-se a mediana, não a média: a cauda de geração é longa.
- **Mesmo roteiro** entre variantes. Comparar variante com pergunta diferente não compara
  nada.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.agent import tools                              # noqa: E402
from src.agent.agent import Agente                       # noqa: E402
from src.agent.cli import ROTEIRO                        # noqa: E402
from src.agent.llm import ClienteLLM                     # noqa: E402
from src.agent.loader import Repositorio                 # noqa: E402


class Sonda:
    """Envolve o cliente para medir cada ida ao modelo sem alterar o comportamento."""

    def __init__(self, cliente: ClienteLLM) -> None:
        self._cliente = cliente
        self.config = cliente.config
        self.idas: list[dict] = []

    def conversar(self, mensagens, ferramentas, ao_token=None):
        # `default=str` não é zelo: a partir da SEGUNDA ida as mensagens carregam
        # `ChamadaFerramenta`, que é dataclass e não serializa. Sem isto o json.dumps
        # estourava DENTRO da sonda, o agente capturava como "falha ao falar com o
        # modelo", e o turno virava uma mensagem de erro de 86 caracteres — que o
        # guardrail aprova, porque não há numeral para conferir.
        #
        # O resultado era uma tabela em que a variante media 4,3s contra os 9,8s reais,
        # com "ok=sim" em todas as linhas. O instrumento estava quebrando o que media, e
        # a quebra se disfarçava de melhoria.
        def _tam(obj) -> int:
            return len(json.dumps(obj, ensure_ascii=False, default=str))

        entrada = sum(_tam(m) for m in mensagens) + _tam(ferramentas)
        t0 = time.perf_counter()
        primeiro: list[float] = []

        def espiar(pedaco: str) -> None:
            if not primeiro:
                primeiro.append(time.perf_counter() - t0)
            if ao_token is not None:
                ao_token(pedaco)

        resp = self._cliente.conversar(
            mensagens, ferramentas, ao_token=(espiar if ao_token is not None else None))
        self.idas.append({
            "segundos": time.perf_counter() - t0,
            "entrada_chars": entrada,
            "saida_chars": len(resp.texto or ""),
            "ferramenta": bool(resp.quer_ferramenta),
            "primeiro_token": primeiro[0] if primeiro else None,
        })
        return resp


def uma_rodada(repo: Repositorio, streaming: bool) -> list[dict]:
    linhas = []
    for rotulo, pergunta in ROTEIRO:
        agente = Agente(repo=repo, modo="online")
        sonda = Sonda(agente.cliente)
        agente.cliente = sonda

        t0 = time.perf_counter()
        primeiro: list[float] = []

        def ouvir(marco):
            if marco.get("evento") == "token" and not primeiro:
                primeiro.append(time.perf_counter() - t0)

        turno = agente.responder(pergunta, ao_progredir=(ouvir if streaming else None))
        linhas.append({
            "rotulo": rotulo,
            "total": time.perf_counter() - t0,
            "idas": sonda.idas,
            "primeiro_token": primeiro[0] if primeiro else None,
            "ok": bool(turno.veredito and turno.veredito.ok),
            "resposta_chars": len(turno.resposta),
        })
    return linhas


VARIANTES = {
    # nome          streaming  pré-busca especulativa
    "base":        (False,     False),
    "stream":      (True,      False),
    "pre":         (False,     True),
    "pre+stream":  (True,      True),
}


def medir(variante: str, repeticoes: int) -> dict:
    if variante not in VARIANTES:
        raise SystemExit(f"variante desconhecida: {variante}. Use: {', '.join(VARIANTES)}")
    streaming, pre = VARIANTES[variante]
    # O flag é lido dentro do laço do turno, então basta ajustá-lo aqui.
    os.environ["OFL_PRE_FERRAMENTA"] = "1" if pre else "0"

    repo = Repositorio()
    repo.fato

    print(f"\n=== {variante} ===", flush=True)
    print("  aquecendo (descartado)…", flush=True)
    uma_rodada(repo, streaming)

    rodadas = []
    for i in range(repeticoes):
        print(f"  rodada {i + 1}/{repeticoes}…", flush=True)
        rodadas.append(uma_rodada(repo, streaming))

    por_pergunta = {}
    for rotulo in [r for r, _ in ROTEIRO]:
        amostras = [l for rod in rodadas for l in rod if l["rotulo"] == rotulo]
        totais = [a["total"] for a in amostras]
        idas1 = [a["idas"][0]["segundos"] for a in amostras if a["idas"]]
        idas2 = [a["idas"][1]["segundos"] for a in amostras if len(a["idas"]) > 1]
        primeiros = [a["primeiro_token"] for a in amostras if a["primeiro_token"]]
        por_pergunta[rotulo] = {
            "total_mediana": statistics.median(totais),
            "ida1_mediana": statistics.median(idas1) if idas1 else None,
            "ida2_mediana": statistics.median(idas2) if idas2 else None,
            "entrada_total": statistics.median(
                [sum(i["entrada_chars"] for i in a["idas"]) for a in amostras]),
            "saida_total": statistics.median(
                [sum(i["saida_chars"] for i in a["idas"]) for a in amostras]),
            "n_idas": statistics.median([len(a["idas"]) for a in amostras]),
            "primeiro_token": statistics.median(primeiros) if primeiros else None,
            "ok": all(a["ok"] for a in amostras),
            # A coluna que faltava e sem a qual a medição mente: um turno que falha cedo
            # devolve texto curto ou vazio, o guardrail aprova (não há numeral para
            # conferir) e a variante aparece como a MAIS RÁPIDA da tabela. Aconteceu:
            # 4,31s contra 9,8s reais, com resposta vazia e "ok=sim".
            "resposta_chars": statistics.median([a["resposta_chars"] for a in amostras]),
        }

    todos = [l["total"] for rod in rodadas for l in rod]
    cfg = ClienteLLM().config
    return {
        "variante": variante,
        "modelo": cfg.descricao,
        "tool_calling": cfg.tool_calling,
        "repeticoes": repeticoes,
        "p50_turno": statistics.median(todos),
        "soma_roteiro": statistics.median([sum(l["total"] for l in rod) for rod in rodadas]),
        "por_pergunta": por_pergunta,
    }


def imprimir(res: dict) -> None:
    print(f"\n  modelo={res['modelo']} tool_calling={res['tool_calling']} "
          f"repeticoes={res['repeticoes']}")
    print(f"  {'pergunta':16s} {'total':>7s} {'ida1':>7s} {'ida2':>7s} {'idas':>5s} "
          f"{'entrada':>8s} {'resp':>6s} {'1otok':>7s}  ok")
    for rotulo, m in res["por_pergunta"].items():
        f = lambda v: f"{v:7.2f}" if v is not None else "      —"  # noqa: E731
        # `resp` é a defesa contra a falha rápida: turno vazio não pode passar por veloz.
        alerta = "  <- RESPOSTA CURTA" if m["resposta_chars"] < 40 else ""
        print(f"  {rotulo:16s} {f(m['total_mediana'])} {f(m['ida1_mediana'])} "
              f"{f(m['ida2_mediana'])} {m['n_idas']:5.0f} {m['entrada_total']:8.0f} "
              f"{m['resposta_chars']:6.0f} {f(m['primeiro_token'])}  "
              f"{'sim' if m['ok'] else 'NAO'}{alerta}")
    print(f"  {'SOMA/p50':16s} {res['soma_roteiro']:7.2f} "
          f"p50={res['p50_turno']:.2f}s")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variantes", default="base",
                    help="base, stream, pre, pre+stream (separadas por virgula)")
    ap.add_argument("--repeticoes", type=int, default=2)
    ap.add_argument("--saida", type=Path, default=None)
    args = ap.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    resultados = []
    for v in [x.strip() for x in args.variantes.split(",") if x.strip()]:
        r = medir(v, args.repeticoes)
        imprimir(r)
        resultados.append(r)
        # Grava a CADA variante, não no fim. Uma execução destas custa minutos de GPU, e
        # a primeira versão deste script perdeu uma medição inteira por estourar numa
        # linha de relatório depois de todas as rodadas terem rodado.
        if args.saida:
            args.saida.parent.mkdir(parents=True, exist_ok=True)
            args.saida.write_text(json.dumps(resultados, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
            print(f"  (parcial gravado em {args.saida})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
