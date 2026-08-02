"""Matriz de confusão da escolha de ferramenta, a partir do JSON do benchmark.

Por que isto existe separado do `bench.py`: o resumo do benchmark publica
`tool_selection` como uma taxa única, e uma taxa esconde a única pergunta que
importa quando ela cai — *para onde* foi a decisão errada. Um modelo que
responde `query_data` para tudo e um modelo que confunde `scenario_impact` com
`event_effect` podem sair com a mesma porcentagem e são problemas diferentes: o
primeiro ignora a pergunta, o segundo entendeu a pergunta e errou o instrumento.

Duas decisões de medição, e as duas mudam números publicados.

1. `bench.py:245` define `ferramenta_ok = caso.ferramenta in usadas`, ou seja,
   PERTINÊNCIA: se o modelo chamou três ferramentas e uma delas era a certa,
   conta como acerto. Não é uma escolha ruim para o resumo — o agente de fato
   chegou à ferramenta —, mas não é o que uma matriz de confusão mede. Aqui a
   linha é a PRIMEIRA chamada, que é a decisão que o modelo tomou olhando só
   para a pergunta. As duas leituras saem lado a lado em `pertinencia_vs_primeira`
   justamente para que a diferença apareça em vez de ser escolhida em silêncio.

2. A matriz não é 5x5. Onze dos 42 casos esperam NENHUMA ferramenta — oito
   porque a pergunta tem de ser recusada (parâmetro fora de faixa, incerteza que
   a base não resolve) e três porque a resposta certa é uma explicação. Cortar
   essas linhas apagaria exatamente a competência mais difícil, que é não agir.
   E a coluna `INEXISTENTE` existe porque um modelo já inventou o nome
   `scenario` em modo nativo; no modo gramática isso é impossível por construção,
   e essa assimetria é resultado, não ruído.
"""

from __future__ import annotations

import json
from pathlib import Path

from src.agent import tools
from src.agent.bench import SAIDA_PADRAO

FERRAMENTAS: tuple[str, ...] = tuple(f["name"] for f in tools.ESPECIFICACOES)
NENHUMA = "(nenhuma)"
INEXISTENTE = "(inexistente)"

LINHAS: tuple[str, ...] = FERRAMENTAS + (NENHUMA,)
COLUNAS: tuple[str, ...] = FERRAMENTAS + (NENHUMA, INEXISTENTE)


def _primeira(execucao: dict) -> str:
    """A ferramenta que o modelo escolheu, normalizada para uma coluna da matriz."""
    usadas = execucao.get("ferramentas_usadas") or []
    if not usadas:
        return NENHUMA
    return usadas[0] if usadas[0] in FERRAMENTAS else INEXISTENTE


def _esperada(execucao: dict) -> str:
    return execucao.get("ferramenta_esperada") or NENHUMA


def matriz(execucoes: list[dict]) -> dict:
    """Contagens `esperada -> primeira escolhida`, mais as duas leituras da taxa."""
    contagem = {linha: {coluna: 0 for coluna in COLUNAS} for linha in LINHAS}
    for execucao in execucoes:
        contagem[_esperada(execucao)][_primeira(execucao)] += 1

    # Só as execuções com ferramenta esperada entram na taxa, para bater com o
    # denominador de `tool_selection` do benchmark (bench.py:360 ignora None).
    com_alvo = [e for e in execucoes if e.get("ferramenta_esperada")]
    por_pertinencia = sum(
        1 for e in com_alvo
        if e["ferramenta_esperada"] in (e.get("ferramentas_usadas") or []))
    por_primeira = sum(
        1 for e in com_alvo if _primeira(e) == e["ferramenta_esperada"])

    inventadas = sum(
        1 for e in execucoes
        for t in (e.get("ferramentas_usadas") or []) if t not in FERRAMENTAS)

    def _pct(n: int) -> float | None:
        return round(100.0 * n / len(com_alvo), 1) if com_alvo else None

    return {
        "linhas": list(LINHAS),
        "colunas": list(COLUNAS),
        "contagem": contagem,
        "pertinencia_vs_primeira": {
            "n": len(com_alvo),
            "pertinencia_pct": _pct(por_pertinencia),
            "primeira_escolha_pct": _pct(por_primeira),
            "nota": "pertinencia e o criterio do bench.py (a certa esta entre as "
                    "chamadas); primeira_escolha e a decisao inicial do modelo.",
        },
        "multi_ferramenta": sum(
            1 for e in execucoes if len(e.get("ferramentas_usadas") or []) > 1),
        "nomes_inventados": inventadas,
    }


def de_relatorio(relatorio: dict) -> dict:
    """Uma matriz por modelo x modo, mais a agregada de todos os modelos."""
    por_modelo: dict[str, dict] = {}
    agregado: dict[str, list[dict]] = {}
    for modelo in relatorio.get("modelos", []):
        modos = modelo.get("modos")
        if not isinstance(modos, dict):
            continue                       # modelo em andamento ou com erro
        for modo, dados in modos.items():
            execucoes = dados.get("execucoes") or []
            if not execucoes:
                continue
            # A chave inclui a BASE. Sem ela, um modelo medido em duas bases perdia
            # a primeira em silêncio — `[modo] = ...` sobrescreve — e a matriz saía
            # com metade das corridas sem que nada acusasse.
            rotulo = f"{modelo['modelo']} @ {modelo.get('base') or 'real'}"
            por_modelo.setdefault(rotulo, {})[modo] = matriz(execucoes)
            # O agregado também separa por base: misturar as duas somaria decisões
            # tomadas sobre dados diferentes numa célula só.
            agregado.setdefault((modo, modelo.get("base") or "real"), []).extend(execucoes)
    return {
        "bases": [b.get("base") for b in (relatorio.get("bases") or [])],
        "por_modelo": por_modelo,
        "por_modo": {f"{modo} @ {base}": matriz(exs)
                     for (modo, base), exs in agregado.items()},
    }


def em_markdown(m: dict, titulo: str) -> str:
    """Uma tabela por matriz. Zeros viram '·' porque a diagonal tem de saltar."""
    largura = max(len(c) for c in COLUNAS)
    linhas = [f"### {titulo}", "",
              "| esperada \\ escolhida | " + " | ".join(
                  c.ljust(largura) for c in COLUNAS) + " |",
              "|---" * (len(COLUNAS) + 1) + "|"]
    for nome in LINHAS:
        celulas = []
        for coluna in COLUNAS:
            n = m["contagem"][nome][coluna]
            marca = f"**{n}**" if nome == coluna and n else (str(n) if n else "·")
            celulas.append(marca.ljust(largura))
        linhas.append(f"| {nome} | " + " | ".join(celulas) + " |")
    p = m["pertinencia_vs_primeira"]
    linhas += ["", f"Pertinência {p['pertinencia_pct']}% · primeira escolha "
                   f"{p['primeira_escolha_pct']}% · n={p['n']} · "
                   f"multi-ferramenta {m['multi_ferramenta']} · "
                   f"nomes inventados {m['nomes_inventados']}", ""]
    return "\n".join(linhas)


def publicar(entrada: str = SAIDA_PADRAO,
             saida: str = "reports/matriz_confusao.json",
             markdown: str = "") -> int:
    """Deriva a matriz de confusão do JSON do bench e grava `saida` (+ opcional md)."""
    relatorio = json.loads(Path(entrada).read_text(encoding="utf-8"))
    resultado = de_relatorio(relatorio)
    resultado["fonte"] = entrada
    Path(saida).write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f">>> {saida}")

    partes = [em_markdown(m, f"todos os modelos — modo {modo}")
              for modo, m in sorted(resultado["por_modo"].items())]
    for modelo, modos in resultado["por_modelo"].items():
        partes += [em_markdown(m, f"{modelo} — modo {modo}")
                   for modo, m in sorted(modos.items())]
    texto = "\n".join(partes)
    if markdown:
        Path(markdown).write_text(texto, encoding="utf-8")
        print(f">>> {markdown}")
    else:
        print(texto)
    return 0


if __name__ == "__main__":
    # Os argumentos moram em `src/cli.py`; aqui só se delega.
    from src.cli import main as _mall

    raise SystemExit(_mall(["matriz", *sys.argv[1:]]))
