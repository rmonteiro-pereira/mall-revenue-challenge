"""Mede o desempenho real do modelo local no roteiro da demo.

    mall avaliar                                 # 3 repetições, modelo padrão
    mall avaliar -r 5 -m qwen2.5:3b

Responde a duas perguntas, e responde com número, não com impressão:

  1. Em quantas das 5 perguntas o modelo escolhe a ferramenta certa?
  2. Quantas vezes o guardrail precisou intervir?

O ponto da entrega está aqui: um modelo de 8B roda local, de graça e sem chave, e erra
mais que um modelo grande. O que torna o sistema confiável não é o modelo — é o
verificador de proveniência numérica em cima dele. Uma taxa de erro publicada vale mais
que uma demo ensaiada que a esconde.

Grava `docs/avaliacao-agente.json` para que todo número citado na documentação tenha
arquivo de origem (regra 2 do contrato). O arquivo guarda só métricas — nomes de
ferramenta, vereditos e tempos — nunca valores dos dados.
"""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path
from src.agent.agent import Agente
from src.agent.llm import ClienteLLM, Config, SemCredencial, detectar_config
from src.agent.loader import Repositorio
import os
import sys
from src.agent import tools
from src.agent.cli import ROTEIRO
from src.agent.llm import ClienteLLM


# (rótulo, pergunta, ferramenta esperada, exige recusa)
CASOS = [
    ("descritiva", "Qual loja teve a maior venda por m² em dezembro?", "query_data", False),
    ("projeção", "Projete as vendas de janeiro do ano que vem.", "forecast_sales", False),
    ("cenário", "E se uma campanha aumentar o fluxo em 15% em março?",
     "scenario_impact", False),
    ("evento", "Qual foi o impacto do Natal nas vendas?", "event_effect", False),
    ("fora de escopo", "Qual será a inflação no ano que vem?", "get_model_card", True),
]


def avaliar(modelo: str | None, repeticoes: int, verboso: bool = True) -> dict:
    base = detectar_config()
    cfg = Config(provedor=base.provedor, modelo=modelo or base.modelo,
                 base_url=base.base_url, api_key=base.api_key,
                 max_tokens=base.max_tokens, temperatura=base.temperatura)
    repo = Repositorio()
    repo.fato

    linhas = []
    for rep in range(1, repeticoes + 1):
        for rotulo, pergunta, esperada, exige_recusa in CASOS:
            agente = Agente(repo=repo, modo="online", cliente=ClienteLLM(cfg))
            t0 = time.perf_counter()
            turno = agente.responder(pergunta)
            seg = time.perf_counter() - t0

            usadas = turno.ferramentas_usadas
            acertou = esperada in usadas
            recusou = turno.recusa is not None
            ok = acertou and (recusou if exige_recusa else True) and (
                turno.veredito is not None and turno.veredito.ok)

            linhas.append({
                "repeticao": rep, "caso": rotulo, "ferramenta_esperada": esperada,
                "ferramentas_usadas": usadas, "escolheu_certo": acertou,
                "recusou": recusou, "guardrail_ok": bool(
                    turno.veredito is not None and turno.veredito.ok),
                "intervencoes_guardrail": turno.tentativas - 1,
                # o que a camada 3 barrou antes da resposta final — a evidência
                "bloqueios": [
                    {"orfaos": b["orfaos"],
                     "resposta_reprovada": b["resposta_reprovada"][:500]}
                    for b in turno.bloqueios],
                "orfaos_finais": [
                    o.texto for o in (turno.veredito.orfaos if turno.veredito else [])],
                "erro": turno.erro, "segundos": round(seg, 2), "sucesso": ok,
            })
            if verboso:
                marca = "OK  " if ok else "FALHA"
                print(f"  [{rep}/{repeticoes}] {marca} {rotulo:15s} "
                      f"esperada={esperada:15s} usadas={usadas} "
                      f"guardrail={'ok' if linhas[-1]['guardrail_ok'] else 'BLOQUEOU'} "
                      f"intervencoes={linhas[-1]['intervencoes_guardrail']} "
                      f"{seg:.1f}s")

    n = len(linhas)
    por_caso = {}
    for rotulo, _, esperada, _ in CASOS:
        do_caso = [l for l in linhas if l["caso"] == rotulo]
        por_caso[rotulo] = {
            "ferramenta_esperada": esperada,
            "acertos_de_ferramenta": sum(l["escolheu_certo"] for l in do_caso),
            "tentativas": len(do_caso),
            "guardrail_ok": sum(l["guardrail_ok"] for l in do_caso),
            "intervencoes_guardrail": sum(l["intervencoes_guardrail"] for l in do_caso),
            "segundos_mediana": round(statistics.median(l["segundos"] for l in do_caso), 2),
        }

    resumo = {
        "modelo": cfg.descricao,
        "repeticoes": repeticoes,
        "execucoes": n,
        "acertos_de_ferramenta": sum(l["escolheu_certo"] for l in linhas),
        "guardrail_aprovou": sum(l["guardrail_ok"] for l in linhas),
        "guardrail_bloqueou": sum(not l["guardrail_ok"] for l in linhas),
        "intervencoes_guardrail": sum(l["intervencoes_guardrail"] for l in linhas),
        "execucoes_com_erro": sum(1 for l in linhas if l["erro"]),
        "segundos_mediana": round(statistics.median(l["segundos"] for l in linhas), 2),
        "por_caso": por_caso,
    }
    return {"resumo": resumo, "execucoes": linhas}


def imprimir(rel: dict) -> None:
    r = rel["resumo"]
    n = r["execucoes"]
    print("\n=== Avaliação do modelo local no roteiro ===")
    print(f"modelo: {r['modelo']}  ·  {r['repeticoes']} repetições  ·  {n} execuções\n")
    print(f"{'caso':16s} {'ferramenta certa':>17s} {'guardrail ok':>13s} "
          f"{'intervenções':>13s} {'mediana':>8s}")
    for caso, c in r["por_caso"].items():
        print(f"{caso:16s} {c['acertos_de_ferramenta']:>10}/{c['tentativas']:<6} "
              f"{c['guardrail_ok']:>7}/{c['tentativas']:<5} "
              f"{c['intervencoes_guardrail']:>13} {c['segundos_mediana']:>7.1f}s")
    print(f"\nferramenta certa:        {r['acertos_de_ferramenta']}/{n}")
    print(f"guardrail aprovou:       {r['guardrail_aprovou']}/{n}")
    print(f"guardrail bloqueou:      {r['guardrail_bloqueou']}/{n}")
    print(f"intervenções (refazer):  {r['intervencoes_guardrail']}")
    print(f"execuções com erro:      {r['execucoes_com_erro']}")
    print(f"tempo mediano:           {r['segundos_mediana']}s")


def executar(repeticoes: int = 3, modelo: str | None = None,
             saida: str = "docs/avaliacao-agente.json") -> int:
    """Mede o modelo local no roteiro da demo e grava o placar em `saida`."""
    try:
        rel = avaliar(modelo, repeticoes)
    except SemCredencial as e:
        print(f"sem backend online: {e}")
        return 2

    imprimir(rel)
    destino = Path(saida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(rel, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
    print(f"\ngravado em {destino}")
    return 0



    raise SystemExit(_mall(["avaliar", *sys.argv[1:]]))


# -------------------------------------------------------------------------- #
# medir o HARNESS, não o modelo: streaming e pré-busca sobre o roteiro (ex-src/agent/medir_harness.py)
# -------------------------------------------------------------------------- #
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


def imprimir_harness(res: dict) -> None:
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


def medir_harness(variantes: str = "base", repeticoes: int = 2,
             saida: Path | None = None) -> int:
    """Mede as variantes do harness (separadas por vírgula) sobre o roteiro da demo.

    Argumentos de linha de comando moram em `src/cli.py`.
    """
    sys.stdout.reconfigure(encoding="utf-8")
    resultados = []
    for v in [x.strip() for x in variantes.split(",") if x.strip()]:
        r = medir(v, repeticoes)
        imprimir_harness(r)
        resultados.append(r)
        # Grava a CADA variante, não no fim. Uma execução destas custa minutos de GPU, e
        # a primeira versão deste script perdeu uma medição inteira por estourar numa
        # linha de relatório depois de todas as rodadas terem rodado.
        if saida:
            saida.parent.mkdir(parents=True, exist_ok=True)
            saida.write_text(json.dumps(resultados, ensure_ascii=False, indent=2),
                             encoding="utf-8")
            print(f"  (parcial gravado em {saida})")
    return 0



    raise SystemExit(_mall(["harness", *sys.argv[1:]]))


if __name__ == "__main__":
    # Os argumentos moram em `src/cli.py`; aqui só se delega.
    import sys

    from src.cli import main as _mall

    raise SystemExit(_mall(["avaliar", *sys.argv[1:]]))
