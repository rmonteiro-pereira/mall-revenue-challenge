"""Mede o desempenho real do modelo local no roteiro da demo.

    python -m src.agent.avaliar                  # 3 repetições, modelo padrão
    python -m src.agent.avaliar -r 5 -m qwen2.5:3b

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

import argparse
import json
import statistics
import time
from pathlib import Path

from .agent import Agente
from .llm import ClienteLLM, Config, SemCredencial, detectar_config
from .loader import Repositorio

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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Mede o modelo local no roteiro da demo.")
    ap.add_argument("-r", "--repeticoes", type=int, default=3)
    ap.add_argument("-m", "--modelo", default=None, help="ex.: qwen2.5:3b")
    ap.add_argument("-o", "--saida", default="docs/avaliacao-agente.json")
    args = ap.parse_args(argv)

    try:
        rel = avaliar(args.modelo, args.repeticoes)
    except SemCredencial as e:
        print(f"sem backend online: {e}")
        return 2

    imprimir(rel)
    destino = Path(args.saida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(rel, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
    print(f"\ngravado em {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
