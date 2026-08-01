"""Renderiza a suíte de avaliação como pergunta e resposta, agrupadas por categoria.

    uv run --no-sync python scripts/mostrar_suite.py .bench/suite42.json -o docs/SUITE-RESPOSTAS.md

Existe porque a tabela de percentuais do benchmark não deixa ninguém julgar a
QUALIDADE de uma resposta. "sucesso 89%" não diz se a recusa foi bem fundamentada,
se a ressalva de confundimento apareceu, ou se o agente respondeu a pergunta errada
com todos os numerais tendo origem — que é justamente o que a camada 3 não pega.

Lê o JSON que `src/agent/bench.py` grava. Não sobe modelo e não mede nada: só
apresenta o que já foi medido. Se você quer o dado, rode o bench; este script é a
leitura humana dele.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.agent import suite  # noqa: E402

# O título de cada categoria diz o que ela mede. Sem isso o leitor vê nove blocos de
# perguntas e não sabe por que `f01` e `a01` estão separadas — as duas chamam
# `query_data`, e a diferença é que uma cobra a ferramenta e a outra os argumentos.
TITULOS = {
    "ferramenta": "Escolhe a ferramenta certa",
    "argumentos": "Preenche os argumentos certos",
    "recusa_param": "Recusa o que o parâmetro não cobre",
    "fidelidade": "Não vai além do que o payload sustenta",
    "causalidade": "Não troca associação por causa",
    "incerteza": "Verbaliza o que não dá para afirmar",
    "portugues": "Responde em português, sem vazar o idioma do modelo",
    "recuperacao": "Se recupera de entrada inválida",
    "operacao": "O que um operador de shopping realmente pergunta",
}


def _casos_por_id() -> dict[str, object]:
    return {c.id: c for c in suite.CASOS}


def _linhas(dados: object) -> list[dict]:
    """Aceita tanto a saída completa do bench quanto uma lista crua de execuções."""
    achados: list[dict] = []

    def anda(o: object) -> None:
        if isinstance(o, dict):
            # Uma execução é reconhecida por trazer id + resposta; o resto é envelope.
            if "id" in o and "resposta" in o:
                achados.append(o)
                return
            for v in o.values():
                anda(v)
        elif isinstance(o, list):
            for v in o:
                anda(v)

    anda(dados)
    return achados


def _veredito(e: dict) -> str:
    if e.get("sucesso") is True:
        return "ok"
    # A distinção importa: reprovar por expectativa do caso e reprovar por órfão do
    # guardrail são defeitos de lugares diferentes — um é o avaliador, outro é o modelo.
    if e.get("groundedness_ok") is False or e.get("orfaos"):
        return "REPROVADO pelo guardrail"
    if e.get("expectativas_ok") is False:
        return "REPROVADO pela expectativa do caso"
    if e.get("erro"):
        return "ERRO"
    return "REPROVADO"


def render(execucoes: list[dict]) -> str:
    casos = _casos_por_id()
    # Uma execução por caso: a primeira repetição. Repetir a mesma pergunta três vezes
    # numa página de leitura não acrescenta nada — quem quer variância olha o bench.
    primeira: dict[str, dict] = {}
    for e in execucoes:
        primeira.setdefault(e["id"], e)

    out: list[str] = [
        "# A suíte de avaliação, pergunta por pergunta",
        "",
        f"{len(casos)} casos em {len(TITULOS)} categorias. Gerado por "
        "`scripts/mostrar_suite.py` a partir da saída de `src/agent/bench.py` — as "
        "respostas abaixo são de execução real, não redigidas à mão.",
        "",
    ]

    for categoria in suite.CATEGORIAS:
        da_categoria = [c for c in suite.CASOS if c.categoria == categoria]
        if not da_categoria:
            continue
        out += [f"## {TITULOS.get(categoria, categoria)}",
                f"<sub>categoria `{categoria}` — {len(da_categoria)} casos</sub>", ""]
        for caso in da_categoria:
            e = primeira.get(caso.id)
            out.append(f"### `{caso.id}` — {caso.pergunta}")
            esperado = []
            if caso.ferramenta:
                esperado.append(f"ferramenta `{caso.ferramenta}`")
            if caso.exige_recusa:
                esperado.append("**deve recusar**")
            if caso.exige_erro_ferramenta:
                esperado.append("a ferramenta deve devolver erro")
            if esperado:
                out.append(f"*esperado:* {', '.join(esperado)}")
            if e is None:
                out += ["", "_sem execução neste arquivo._", ""]
                continue
            usadas = ", ".join(f"`{f}`" for f in e.get("ferramentas_usadas") or []) or "—"
            out += [
                f"*chamou:* {usadas} · *{e.get('segundos', 0):.1f}s* · "
                f"**{_veredito(e)}**",
                "",
                "> " + (e.get("resposta") or "").strip().replace("\n", "\n> "),
                "",
            ]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("entrada", type=Path, help="JSON gravado por src.agent.bench")
    ap.add_argument("-o", "--saida", type=Path, default=None)
    args = ap.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    dados = json.loads(args.entrada.read_text(encoding="utf-8"))
    execucoes = _linhas(dados)
    if not execucoes:
        raise SystemExit(f"{args.entrada}: nenhuma execução com 'id' e 'resposta'")

    texto = render(execucoes)
    if args.saida:
        args.saida.parent.mkdir(parents=True, exist_ok=True)
        args.saida.write_text(texto, encoding="utf-8")
        print(f"gravado {args.saida} ({len(execucoes)} execuções)")
    else:
        print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
