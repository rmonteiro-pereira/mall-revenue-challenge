"""Re-derive the "Fatos medidos" table of docs/CONTRATO.md from CH-1's tidy files.

The contract asks every lane to confirm these on day 1 and to treat a divergence as a finding, not
as a typo. This module is CH-4's confirmation, and it is worth keeping around: CH-4 prints these
numbers in the report and on the slide, so if CH-1 ever regenerates the CSVs and a figure moves,
this is what catches it before an evaluator does.

Where a quantity has more than one defensible estimator, every variant is printed. That is the
point of the contract's own warning: "diga qual estimador você usa".

**Which base is mounted decides what can be compared.** Every figure the contract publishes was
measured on the employer's base. The synthetic substitute reproduces the *structure* of the problem
and never the values, so comparing its digits against the contract's is wrong by construction — it
would report as a divergence exactly what the generator promises. On the substitute this module
therefore checks only what survives the substitution: the shape of the base, the direction of each
effect, and the properties the narrative depends on. `data/processed/_fonte.json` says which base is
mounted; `detectar_fonte()` reads it.

    python -m src.reporting.conferir_contrato
"""

from __future__ import annotations

import math
import sys

from .facts import Livro, by_store, loja_alto_ticket, mean, pearson, sd
from .sources import detectar_fonte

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


def _linha_registro(rotulo: str, obtido: float, esperado: str, casas: int) -> str:
    return f"  [~~ ] {rotulo:<44} obtido {obtido:.{casas}f}   contrato {esperado} (outra base)"


def main() -> int:
    livro = Livro()
    rows = livro.fato_rows
    grupos = by_store(rows)
    divergencias: list[str] = []

    rotulo_base, _frase = detectar_fonte()
    # Só a base do empregador pode ser conferida dígito a dígito contra o contrato: foi sobre ela
    # que o contrato foi medido. Sobre o substituto, o dígito diverge de propósito.
    contratual = rotulo_base == "real"

    def checa(rotulo, obtido, esperado: str, casas=3, *, estrutural=False, faixa=None):
        """Confere um número contra o contrato — quando isso faz sentido.

        `estrutural=True` marca o que o gerador do substituto reproduz exatamente (a forma da
        base), e é conferido nas duas. `faixa=(lo, hi)` é o que sobrevive à substituição em
        direção, mas não em dígito: sobre o substituto vale a faixa, sobre a real vale o contrato.
        Sem nenhum dos dois, o número é apenas registrado quando a base não é a do contrato.
        """
        if contratual or estrutural:
            print(_linha(rotulo, obtido, esperado, casas))
            if abs(obtido - float(esperado)) > _tolerancia(esperado):
                divergencias.append(f"{rotulo}: obtido {obtido:.4f}, contrato {esperado}")
            return
        if faixa is not None:
            lo, hi = faixa
            marca = "ok " if lo <= obtido <= hi else "DIV"
            print(f"  [{marca}] {rotulo:<44} obtido {obtido:.{casas}f}   faixa esperada "
                  f"[{lo:.{casas}f}; {hi:.{casas}f}]")
            if not lo <= obtido <= hi:
                divergencias.append(
                    f"{rotulo}: obtido {obtido:.4f}, fora da faixa [{lo}; {hi}] que o substituto "
                    f"sintético deveria preservar (o contrato, sobre a base real, diz {esperado})"
                )
            return
        print(_linha_registro(rotulo, obtido, esperado, casas))

    print("Conferência da seção 'Fatos medidos' de docs/CONTRATO.md")
    print("Fonte: data/processed/*.csv (fundação)")
    print(f"Base montada: {rotulo_base}.")
    if not contratual:
        print("  Os números do contrato foram medidos sobre a base do empregador. Aqui só se")
        print("  confere o que sobrevive à substituição: forma da base, direção dos efeitos e as")
        print("  propriedades que a narrativa usa. [~~ ] = registrado, não conferido.")
    print()

    print("-- forma da base --")
    checa("linhas", float(len(rows)), "120", 0, estrutural=True)
    checa("lojas", float(len(grupos)), "10", 0, estrutural=True)
    checa("meses distintos", float(len({int(r["mes_num"]) for r in rows})), "12", 0, estrutural=True)
    nulos = sum(1 for r in rows for v in r.values() if v is None)
    checa("células nulas", float(nulos), "0", 0, estrutural=True)
    pares = {(r["evento"], int(r["mes_num"])) for r in rows}
    checa("pares (evento, mês) distintos — evento ≡ mês", float(len(pares)), "12", 0, estrutural=True)

    print("\n-- correlações vendas~aluguel --")
    # A direção é o achado: agrupada alta, within baixa. É isso que o substituto tem de preservar.
    checa("agrupada", pearson([r["vendas_m2"] for r in rows], [r["aluguel_m2"] for r in rows]),
          "0.856", faixa=(0.5, 1.0))
    checa("within, média das correlações por loja",
          mean([pearson([r["vendas_m2"] for r in g], [r["aluguel_m2"] for r in g]) for g in grupos.values()]),
          "0.533", faixa=(0.0, 1.0))
    xs, ys = [], []
    for g in grupos.values():
        ma, mb = mean(r["vendas_m2"] for r in g), mean(r["aluguel_m2"] for r in g)
        xs.extend(r["vendas_m2"] - ma for r in g)
        ys.extend(r["aluguel_m2"] - mb for r in g)
    checa("within, demeanado", pearson(xs, ys), "0.543", faixa=(0.0, 1.0))

    print("\n-- correlações vendas~fluxo --")
    checa("agrupada", pearson([r["vendas_m2"] for r in rows], [r["fluxo_mil"] for r in rows]),
          "0.506", faixa=(0.0, 1.0))
    checa("within, média das correlações por loja",
          mean([pearson([r["vendas_m2"] for r in g], [r["fluxo_mil"] for r in g]) for g in grupos.values()]),
          "0.945", faixa=(0.5, 1.0))
    xs, ys = [], []
    for g in grupos.values():
        ma, mb = mean(r["vendas_m2"] for r in g), mean(r["fluxo_mil"] for r in g)
        xs.extend(r["vendas_m2"] - ma for r in g)
        ys.extend(r["fluxo_mil"] - mb for r in g)
    checa("within, demeanado", pearson(xs, ys), "0.907", faixa=(0.5, 1.0))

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
    # A afirmação do contrato não é "26,57 e 2,67", é "aluguel é atributo de loja". Essa é
    # propriedade, não dígito: vale nas duas bases e é conferida nas duas.
    razao_entre_dentro = sd(medias) / mean(por_loja)
    print(_linha("razão entre/dentro", razao_entre_dentro, None, 2))
    if razao_entre_dentro <= 1.0:
        divergencias.append(
            f"aluguel varia {razao_entre_dentro:.2f}× mais entre lojas do que dentro da loja — "
            "abaixo de 1, o contrato afirma que o aluguel é atributo de loja e esta base não sustenta"
        )

    print("\n-- degrau contratual de julho --")
    media_aluguel = mean(r["aluguel_m2"] for r in rows)
    h1 = mean(r["aluguel_m2"] for r in rows if r["mes_num"] <= 6) / media_aluguel
    h2 = mean(r["aluguel_m2"] for r in rows if r["mes_num"] >= 7) / media_aluguel
    checa("índice H1", h1, "0.9831", 4, faixa=(0.90, 1.00))
    checa("índice H2", h2, "1.0169", 4, faixa=(1.00, 1.10))
    # O degrau é contratual: existe por construção nas duas bases, sobe em julho, e é pequeno.
    checa("degrau H2/H1 − 1 (%)", (h2 / h1 - 1) * 100, "3.43", 2, faixa=(0.5, 10.0))

    print("\n-- aluguel como % das vendas --")
    # Os rótulos saem do dado. O mínimo é da loja de alto ticket na base do empregador; sobre o
    # substituto a permutação perfil→nome é outra, e cravar o nome aqui narraria a loja errada.
    pcts = {r["loja"]: r["aluguel_pct_vendas"] for r in livro.dim}
    loja_min = min(pcts, key=pcts.get)
    loja_max = max(pcts, key=pcts.get)
    checa(f"mínimo ({loja_min})", pcts[loja_min], "7.25", 2, faixa=(5.0, 9.0))
    checa(f"máximo ({loja_max})", pcts[loja_max], "10.10", 2, faixa=(8.0, 14.0))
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
    # "Fluxo é sinal do shopping" só é verdade se as dez séries andarem juntas — a afirmação é o
    # piso da correlação, não o dígito dele.
    checa("correlação mínima de fluxo entre lojas", min(entre), "0.876", faixa=(0.5, 1.0))
    checa("mediana", sorted(entre)[len(entre) // 2], "0.933", faixa=(0.5, 1.0))

    print("\n-- sazonalidade --")
    serie = {int(r["mes_num"]): r for r in livro.serie}
    # Março abaixo da média, novembro e dezembro acima: é o calendário, e o gerador o preserva.
    checa("Março, vendas vs média anual (%)", (serie[3]["indice_vendas"] - 1) * 100, "-17.1", 2,
          faixa=(-60.0, 0.0))
    checa("Março, fluxo vs média anual (%)", (serie[3]["indice_fluxo"] - 1) * 100, "-20.7", 2,
          faixa=(-60.0, 0.0))
    checa("Dezembro, vendas (%)", (serie[12]["indice_vendas"] - 1) * 100, "34.9", 2, faixa=(0.0, 90.0))
    checa("Novembro, vendas (%)", (serie[11]["indice_vendas"] - 1) * 100, "22.5", 2, faixa=(0.0, 90.0))

    print("\n-- vendas por visitante, indexada pela média anual --")
    base_vpv = mean(r["vendas_por_visitante"] for r in livro.serie)
    for mes, esperado in [(9, "1.063"), (3, "1.043"), (11, "0.970"), (12, "0.962"), (1, "0.892")]:
        checa(f"mês {mes}", serie[mes]["vendas_por_visitante"] / base_vpv, esperado)
    # O achado que a recomendação usa não é "1,063 em setembro": é que nos meses de pico o ganho
    # vem de gente a mais, não de ticket a mais — vendas por visitante CAI em novembro e dezembro.
    for mes, nome in [(11, "novembro"), (12, "dezembro")]:
        idx = serie[mes]["vendas_por_visitante"] / base_vpv
        if idx >= 1.0:
            divergencias.append(
                f"vendas por visitante em {nome} está em {idx:.3f} da média anual — o relatório "
                "afirma que nos meses de pico o ganho vem de gente, não de ticket, e esta base não "
                "sustenta isso"
            )

    print("\n-- a loja de alto ticket, destaque da página 2 do dashboard --")
    # Não se procura uma loja pelo nome: procura-se a PROPRIEDADE (maior venda/m² com o menor
    # fluxo) e vê-se qual loja a tem. Na base do empregador é Joias Elegance; no substituto a
    # permutação perfil→nome é sorteada da seed e é outro nome, de propósito.
    achado = loja_alto_ticket(livro)
    ordem_fluxo = sorted(livro.dim, key=lambda r: r["fluxo_mil_medio"])
    ordem_vendas = sorted(livro.dim, key=lambda r: -r["vendas_m2_media"])
    print("      critério: maior razão vendas_m2_media / fluxo_mil_medio")
    print(f"      candidata                        : {achado.loja} "
          f"({achado.razao:.0f} R$/m² por mil visitantes)")
    print(f"      posição em vendas/m² (maior→menor): {achado.pos_vendas}º de {achado.n_lojas}")
    print(f"      posição em fluxo (menor→maior)    : {achado.pos_fluxo}º de {achado.n_lojas}")
    print(f"      folga sobre a 2ª colocada         : {achado.margem:.2f}× ({achado.vice}, "
          f"{achado.vice_razao:.0f})")
    print("      vendas/m², três maiores: " + ", ".join(
        f"{r['loja']} {r['vendas_m2_media']:.2f}" for r in ordem_vendas[:3]))
    print("      fluxo médio, três menores: " + ", ".join(
        f"{r['loja']} {r['fluxo_mil_medio']:.2f}" for r in ordem_fluxo[:3]))
    if achado.confirmada:
        print(f"  [ok ] propriedade sustentada: {achado.motivo}")
    else:
        print("  [DIV] propriedade NÃO sustentada — nenhuma loja pode ser nomeada no destaque.")
        divergencias.append(
            f"loja de alto ticket: {achado.motivo}. O gráfico degrada para anotação genérica e os "
            "fatos que nomeariam a loja levantam PropriedadeAusente — nenhum entregável aponta a "
            "seta para outra loja"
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
