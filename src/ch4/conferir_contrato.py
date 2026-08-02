"""Re-derive the "Fatos medidos" table of docs/CONTRATO.md from CH-1's tidy files.

The contract asks every lane to confirm these on day 1 and to treat a divergence as a finding, not
as a typo. This module is CH-4's confirmation, and it is worth keeping around: CH-4 prints these
numbers in the report and on the slide, so if CH-1 ever regenerates the CSVs and a figure moves,
this is what catches it before an evaluator does.

Where a quantity has more than one defensible estimator, every variant is printed. That is the
point of the contract's own warning: "diga qual estimador você usa".

    python -m src.ch4.conferir_contrato
"""

from __future__ import annotations

import math
import sys

from .facts import Livro, by_store, mean, pearson, sd

def _tolerancia(esperado: str) -> float:
    """Half a unit of the last decimal the contract actually printed.

    The contract quotes 0.856 with three decimals and −17.1 with one. Comparing both at a fixed
    tolerance either lets a real divergence through or reports rounding as a finding. Reading the
    precision off the published string is the only version that means "agrees to what was written".
    """
    casas = len(esperado.partition(".")[2])
    # o epsilon cobre o empate exato: 22.5500 dista 0.05 de "22.5" e a subtração binária devolve
    # 0.050000000000000710, que sem folga vira "divergência" de um valor que só está na fronteira
    return 0.5 * (10 ** -casas) + 1e-9


def _linha(rotulo: str, obtido: float, esperado: str | None, casas: int = 3) -> str:
    if esperado is None:
        return f"      {rotulo:<44} {obtido:.{casas}f}"
    marca = "ok " if abs(obtido - float(esperado)) <= _tolerancia(esperado) else "DIV"
    return f"  [{marca}] {rotulo:<44} obtido {obtido:.{casas}f}   contrato {esperado}"


def main() -> int:
    livro = Livro()
    rows = livro.fato_rows
    grupos = by_store(rows)
    divergencias: list[str] = []

    def checa(rotulo, obtido, esperado: str, casas=3):
        print(_linha(rotulo, obtido, esperado, casas))
        if abs(obtido - float(esperado)) > _tolerancia(esperado):
            divergencias.append(f"{rotulo}: obtido {obtido:.4f}, contrato {esperado}")

    print("Conferência da seção 'Fatos medidos' de docs/CONTRATO.md")
    print("Fonte: data/processed/*.csv (fundação)\n")

    print("-- forma da base --")
    checa("linhas", float(len(rows)), "120", 0)
    checa("lojas", float(len(grupos)), "10", 0)
    checa("meses distintos", float(len({int(r["mes_num"]) for r in rows})), "12", 0)
    nulos = sum(1 for r in rows for v in r.values() if v is None)
    checa("células nulas", float(nulos), "0", 0)
    pares = {(r["evento"], int(r["mes_num"])) for r in rows}
    checa("pares (evento, mês) distintos — evento ≡ mês", float(len(pares)), "12", 0)

    print("\n-- correlações vendas~aluguel --")
    checa("agrupada", pearson([r["vendas_m2"] for r in rows], [r["aluguel_m2"] for r in rows]), "0.856")
    checa("within, média das correlações por loja",
          mean([pearson([r["vendas_m2"] for r in g], [r["aluguel_m2"] for r in g]) for g in grupos.values()]), "0.533")
    xs, ys = [], []
    for g in grupos.values():
        ma, mb = mean(r["vendas_m2"] for r in g), mean(r["aluguel_m2"] for r in g)
        xs.extend(r["vendas_m2"] - ma for r in g)
        ys.extend(r["aluguel_m2"] - mb for r in g)
    checa("within, demeanado", pearson(xs, ys), "0.543")

    print("\n-- correlações vendas~fluxo --")
    checa("agrupada", pearson([r["vendas_m2"] for r in rows], [r["fluxo_mil"] for r in rows]), "0.506")
    checa("within, média das correlações por loja",
          mean([pearson([r["vendas_m2"] for r in g], [r["fluxo_mil"] for r in g]) for g in grupos.values()]), "0.945")
    xs, ys = [], []
    for g in grupos.values():
        ma, mb = mean(r["vendas_m2"] for r in g), mean(r["fluxo_mil"] for r in g)
        xs.extend(r["vendas_m2"] - ma for r in g)
        ys.extend(r["fluxo_mil"] - mb for r in g)
    checa("within, demeanado", pearson(xs, ys), "0.907")

    print("\n-- aluguel: atributo de loja --")
    medias = [mean(r["aluguel_m2"] for r in g) for g in grupos.values()]
    checa("desvio ENTRE lojas (sd das médias, ddof=1)", sd(medias), "26.57", 2)
    resid = []
    for g in grupos.values():
        m = mean(r["aluguel_m2"] for r in g)
        resid.extend(r["aluguel_m2"] - m for r in g)
    ss = sum(x * x for x in resid)
    print("      variantes do desvio DENTRO da loja (contrato diz 2.67):")
    print(_linha("resíduos agrupados, ddof=1 (n−1=119)", math.sqrt(ss / 119), None, 3))
    print(_linha("resíduos agrupados, ddof=0 (n=120)", math.sqrt(ss / 120), None, 3))
    print(_linha("resíduos agrupados, gl = n−k = 110", math.sqrt(ss / 110), None, 3))
    por_loja = [sd([r["aluguel_m2"] for r in g]) for g in grupos.values()]
    print(_linha("média dos desvios por loja (ddof=1)", mean(por_loja), None, 3))
    print(_linha("média dos desvios por loja (ddof=0)", mean([sd([r["aluguel_m2"] for r in g], ddof=0) for g in grupos.values()]), None, 3))
    print(_linha("raiz da média das variâncias por loja", math.sqrt(mean([s * s for s in por_loja])), None, 3))

    print("\n-- degrau contratual de julho --")
    base = mean(r["aluguel_m2"] for r in rows)
    h1 = mean(r["aluguel_m2"] for r in rows if r["mes_num"] <= 6) / base
    h2 = mean(r["aluguel_m2"] for r in rows if r["mes_num"] >= 7) / base
    checa("índice H1", h1, "0.9831", 4)
    checa("índice H2", h2, "1.0169", 4)
    checa("degrau H2/H1 − 1 (%)", (h2 / h1 - 1) * 100, "3.43", 2)

    print("\n-- aluguel como % das vendas --")
    pcts = {r["loja"]: r["aluguel_pct_vendas"] for r in livro.dim}
    checa("mínimo (Joias Elegance)", min(pcts.values()), "7.25", 2)
    checa("máximo (Livraria Horizonte)", max(pcts.values()), "10.10", 2)
    print("      variantes do 'aproximadamente 8,5%' citado no mandato:")
    print(_linha("média simples das 10 lojas", mean(pcts.values()), None, 2))
    tot = 100 * sum(r["aluguel_m2"] for r in rows) / sum(r["vendas_m2"] for r in rows)
    print(_linha("agregado Σaluguel/Σvendas (por m², sem área)", tot, None, 2))
    try:
        num = sum(r["aluguel_m2"] * livro.area(r["loja"]) for r in rows)
        den = sum(r["vendas_m2"] * livro.area(r["loja"]) for r in rows)
        print(_linha("agregado ponderado pela área suposta (comunicação)", 100 * num / den, None, 2))
    except Exception as exc:  # noqa: BLE001
        print(f"      ponderado por área indisponível: {exc}")

    print("\n-- fluxo é sinal do shopping --")
    lojas = sorted(grupos)
    entre = [
        pearson([r["fluxo_mil"] for r in sorted(grupos[a], key=lambda r: r["mes_num"])],
                [r["fluxo_mil"] for r in sorted(grupos[b], key=lambda r: r["mes_num"])])
        for i, a in enumerate(lojas) for b in lojas[i + 1:]
    ]
    checa("correlação mínima de fluxo entre lojas", min(entre), "0.876")
    checa("mediana", sorted(entre)[len(entre) // 2], "0.933")

    print("\n-- sazonalidade --")
    serie = {int(r["mes_num"]): r for r in livro.serie}
    checa("Março, vendas vs média anual (%)", (serie[3]["indice_vendas"] - 1) * 100, "-17.1", 2)
    checa("Março, fluxo vs média anual (%)", (serie[3]["indice_fluxo"] - 1) * 100, "-20.7", 2)
    checa("Dezembro, vendas (%)", (serie[12]["indice_vendas"] - 1) * 100, "34.9", 2)
    checa("Novembro, vendas (%)", (serie[11]["indice_vendas"] - 1) * 100, "22.5", 2)

    print("\n-- vendas por visitante, indexada pela média anual --")
    base_vpv = mean(r["vendas_por_visitante"] for r in livro.serie)
    for mes, esperado in [(9, "1.063"), (3, "1.043"), (11, "0.970"), (12, "0.962"), (1, "0.892")]:
        checa(f"mês {mes}", serie[mes]["vendas_por_visitante"] / base_vpv, esperado)

    print("\n-- Joias Elegance, a loja da página 2 do dashboard --")
    ordem_fluxo = sorted(livro.dim, key=lambda r: r["fluxo_mil_medio"])
    pos_fluxo = [r["loja"] for r in ordem_fluxo].index("Joias Elegance") + 1
    ordem_vendas = sorted(livro.dim, key=lambda r: -r["vendas_m2_media"])
    pos_vendas = [r["loja"] for r in ordem_vendas].index("Joias Elegance") + 1
    print(f"      posição em vendas/m² (maior→menor): {pos_vendas}º de {len(livro.dim)}")
    print(f"      posição em fluxo (menor→maior)    : {pos_fluxo}º de {len(livro.dim)}")
    print("      fluxo médio, três menores: " + ", ".join(
        f"{r['loja']} {r['fluxo_mil_medio']:.2f}" for r in ordem_fluxo[:3]))
    if pos_fluxo != 2:
        divergencias.append(
            f"Joias Elegance é o {pos_fluxo}º menor fluxo, não o 2º menor como diz o mandato da comunicação"
        )

    print()
    if divergencias:
        print(f"{len(divergencias)} divergência(s) — achado, não erro de digitação. Registrar em docs/_processo/CONTRATO-ISSUES.md:")
        for d in divergencias:
            print(f"  - {d}")
        return 1
    print("Sem divergência material com o contrato.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
