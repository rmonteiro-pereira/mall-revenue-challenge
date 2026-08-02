"""Support tables and expected values for the Power BI report.

Two jobs:

1. **Generate the small CSVs Power BI cannot derive itself.** Correlations under three different
   estimators, and the area assumption, are not things DAX should be reimplementing — a second
   implementation is a second chance to disagree with the report. They are computed once here, from
   the same fact book the report and the slide read, and written to `powerbi/dados_apoio/`.

2. **Print the expected value of every number on every page**, so the person assembling the file in
   Power BI Desktop can tick them off. CH-1's `docs/POWERBI-IMPORT.md` §3 already covers "did the
   import corrupt the data"; this covers "does the dashboard say what the report says".

    python -m src.ch4 dashboard
"""

from __future__ import annotations

import csv

from . import fmt
from .facts import Livro, loja_alto_ticket, mean
from .sources import REPO_ROOT, FonteAusente

APOIO = REPO_ROOT / "powerbi" / "dados_apoio"

CABECALHO = (
    "# Gerado por `python -m src.ch4 dashboard` a partir de data/processed/ e config/.\n"
    "# Não edite à mão: o próximo build sobrescreve.\n"
)


def _escrever(nome: str, colunas: list[str], linhas: list[list]) -> str:
    APOIO.mkdir(parents=True, exist_ok=True)
    caminho = APOIO / nome
    with caminho.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(colunas)
        w.writerows(linhas)
    return f"powerbi/dados_apoio/{nome}"


def gerar_correlacoes(livro: Livro) -> str:
    """The bar pair on page 2. Each row carries its estimator, because that is the whole point."""
    linhas = [
        ["vendas ~ aluguel", "agrupado", "Todas as 120 observações juntas",
         livro.get("corr_aluguel_pooled").valor],
        ["vendas ~ aluguel", "dentro da loja", "Média das 10 correlações por loja",
         livro.get("corr_aluguel_within_media").valor],
        ["vendas ~ fluxo", "agrupado", "Todas as 120 observações juntas",
         livro.get("corr_fluxo_pooled").valor],
        ["vendas ~ fluxo", "dentro da loja", "Média das 10 correlações por loja",
         livro.get("corr_fluxo_within_media").valor],
    ]
    return _escrever("correlacoes.csv", ["par", "estimador", "definicao", "r"], linhas)


def gerar_areas(livro: Livro) -> str:
    """Lets Power BI turn R$/m² into R$. Kept as a separate table so the assumption stays visible
    in the model instead of disappearing into a hardcoded DAX constant."""
    lojas = livro.areas["lojas"]
    linhas = [[loja, lojas[loja]["area_m2"], lojas[loja].get("segmento", "")]
              for loja in sorted(lojas)]
    return _escrever("premissa_area.csv", ["loja", "area_m2", "segmento"], linhas)


def gerar_cenario(livro: Livro) -> str:
    """CH-2's March scenario grid, page 3. The `$` in CH-2's JSON key is fine in JSON and a bad
    column name in DAX, so it is renamed here — the only change made to their numbers."""
    linhas = [
        [linha["lift_fluxo_pct"], linha["ganho_vendas_pct"],
         linha["vendas_m2_projetada"], linha["ganho_r$_por_m2"]]
        for linha in livro.insights["cenario_marco"]["grade"]
    ]
    return _escrever(
        "cenario_marco.csv",
        ["lift_fluxo_pct", "ganho_vendas_pct", "vendas_m2_projetada", "ganho_rs_por_m2"],
        linhas,
    )


def gerar_ajuste_no_periodo(livro: Livro) -> str:
    """Page 3. **In-sample fit, not a forecast** — needs CH-2's unconditional model.

    What this table holds is the observed value of each month of the observed year next to
    what the seasonal model says about that same month. Every row is inside the sample: it
    measures how well the model reproduces the year it was fitted on. It is not, and never
    was, a statement about a future month — the agent's `forecast_sales` is, and it now
    only ever returns months *after* the last observed one.

    The word had to stop covering both. What did **not** change is the file: `projecao.csv`
    and its five column names are the contract the semantic model reads
    (`powerbi/MallRevenue.SemanticModel/definition/tables/projecao.tmdl` pins the names and
    `Columns = 5`), and renaming either would break a report nobody can reopen to refresh.
    The tmdl's own doc comment already calls this "ajuste DENTRO da amostra"; the name that
    was wrong was on this side, and it is the one that moved.
    """
    modelo = livro.sazonal
    mult = {int(k): float(v) for k, v in modelo["multiplicadores_mes"].items()}
    base = mean(r["vendas_m2_media"] for r in livro.serie)
    linhas = []
    for row in sorted(livro.serie, key=lambda r: r["mes_num"]):
        mes = int(row["mes_num"])
        linhas.append([mes, row["mes_nome"], row["evento"],
                       round(row["vendas_m2_media"], 2), round(base * mult[mes], 2)])
    return _escrever(
        "projecao.csv",
        ["mes_num", "mes_nome", "evento", "vendas_m2_observado", "vendas_m2_projetado"],
        linhas,
    )


# --------------------------------------------------------------------- valores esperados

def _bloco(titulo: str, itens: list[tuple[str, str]]) -> str:
    largura = max((len(r) for r, _ in itens), default=0)
    linhas = [f"\n{titulo}"]
    linhas += [f"  {rotulo:<{largura}}  {valor}" for rotulo, valor in itens]
    return "\n".join(linhas)


def valores_esperados(livro: Livro) -> str:
    """Every figure that should appear on a page, so it can be checked against the built file."""
    partes: list[str] = []

    def t(nome: str) -> str:
        return livro.texto(nome)

    total_vendas = sum(r["vendas_m2"] for r in livro.fato_rows)
    total_fluxo = sum(r["fluxo_mil"] for r in livro.fato_rows)
    media_vendas = total_vendas / len(livro.fato_rows)

    partes.append(_bloco("Página 1 — Visão executiva", [
        ("Vendas/m² — média mensal por loja", fmt.brl(media_vendas)),
        ("Vendas/m² — soma das 120 linhas", fmt.brl(total_vendas)),
        ("Fluxo — soma anual das 10 lojas", fmt.num(total_fluxo, 2) + " mil visitantes"),
        ("Aluguel como % das vendas — média entre lojas", t("aluguel_pct_medio")),
        ("Melhor mês (vendas vs média anual)", "Dezembro " + t("dez_vendas_delta")),
        ("Pior mês (vendas vs média anual)", "Março " + t("marco_vendas_delta")),
        ("Março — fluxo vs média anual", t("marco_fluxo_delta")),
        ("Março — evento", t("marco_evento")),
        ("[premissa de área] receita anual do shopping", t("receita_shopping_ano")),
        ("[premissa de área] faturamento anual das lojas", t("receita_lojas_ano")),
        ("[premissa de área] ABL total considerada", t("area_total")),
    ]))

    pagina2 = [
        ("r  vendas~aluguel  agrupado", t("corr_aluguel_pooled")),
        ("r  vendas~aluguel  dentro da loja", t("corr_aluguel_within_media")),
        ("r  vendas~fluxo    agrupado", t("corr_fluxo_pooled")),
        ("r  vendas~fluxo    dentro da loja", t("corr_fluxo_within_media")),
        ("faixa de r por loja (vendas~fluxo)", f"{t('corr_fluxo_loja_min')} a {t('corr_fluxo_loja_max')}"),
        ("desvio do aluguel ENTRE lojas", t("sd_aluguel_entre")),
        ("desvio do aluguel DENTRO da loja", t("sd_aluguel_dentro")),
        ("razão entre/dentro", t("sd_aluguel_razao")),
        ("degrau contratual de julho", t("degrau_julho")),
    ]

    # A loja em destaque na página 2 sai do dado. Quem monta o arquivo precisa do nome para
    # conferir o rótulo do ponto — e, se a base não sustentar a propriedade, precisa saber que o
    # ponto não deve ter rótulo nenhum.
    alto = loja_alto_ticket(livro)
    if alto.confirmada:
        pagina2 += [
            (f"{alto.loja} — vendas/m² média", t("alto_ticket_vendas_m2")),
            (f"{alto.loja} — posição em vendas/m²",
             t("alto_ticket_vendas_posicao") + f" de {alto.n_lojas} (maior)"),
            (f"{alto.loja} — posição em fluxo",
             t("alto_ticket_fluxo_posicao") + f" de {alto.n_lojas} (menor)"),
            ("loja de alto ticket — razão vendas/m² por mil visitantes",
             t("alto_ticket_razao") + f" ({fmt.num(alto.margem, 2)}× a 2ª colocada, {alto.vice})"),
        ]
    else:
        pagina2 += [
            ("loja de alto ticket em destaque", "NENHUMA — não destaque loja alguma na dispersão"),
            ("motivo", alto.motivo),
        ]

    pagina2 += [
        ("aluguel % das vendas — mínimo", f"{t('aluguel_pct_min')} ({t('aluguel_pct_min_loja')})"),
        ("aluguel % das vendas — máximo", f"{t('aluguel_pct_max')} ({t('aluguel_pct_max_loja')})"),
    ]
    partes.append(_bloco("Página 2 — Entre lojas vs dentro da loja", pagina2))

    pagina3: list[tuple[str, str]] = []
    for rotulo, token in [
        ("elasticidade vendas~fluxo", "elasticidade"),
        ("IC 95%", "elasticidade_ic95"),
        ("R² do modelo condicional (dentro da amostra)", "r2_condicional"),
        ("R² do modelo sazonal (dentro da amostra)", "r2_sazonal"),
        ("validação", "loso_metodo"),
        ("erro da validação", "loso_mae"),
        ("cenário — aumento de fluxo em março", "cenario_fluxo_delta"),
        ("cenário — aumento de vendas resultante", "cenario_vendas_delta"),
        ("cenário — ganho em R$/m² no mês", "cenario_ganho_marco_m2"),
        ("[premissa de área] cenário — ganho em R$ no mês", "cenario_ganho_marco"),
    ]:
        try:
            pagina3.append((rotulo, t(token)))
        except FonteAusente as exc:
            pagina3.append((rotulo, f"— pendente: {exc.source.path} ({exc.source.camada})"))
    partes.append(_bloco("Página 3 — Projeção e cenário", pagina3))

    return "\n".join(partes)


def escrever_valores_esperados(livro: Livro) -> str:
    """Write the check-list as a file instead of leaving the numbers typed inside BUILD.md.

    Two reasons, and both bit us. A number copied into a guide drifts the moment CH-1 regenerates
    the CSVs, and nothing catches it. And BUILD.md is committed, so real figures pasted there leak
    exactly what `data/processed/*.csv` is gitignored to protect — the same mistake as committing
    the rendered report. Generated here, gitignored, rebuilt by the command the guide already tells
    you to run.
    """
    destino = REPO_ROOT / "powerbi" / "VALORES-ESPERADOS.md"
    destino.write_text(
        "# Valores esperados no dashboard\n\n"
        "**Gerado** por `python -m src.ch4 dashboard` a partir de `data/processed/`, `reports/` e\n"
        "`config/store_areas.json`. Não editar à mão e não commitar: os números saem da base real.\n\n"
        "Confira cada linha contra o dashboard montado. Qualquer valor 100× maior é a armadilha de\n"
        "cultura de `docs/POWERBI-IMPORT.md` §1; texto com `Ã` é a de encoding.\n\n"
        f"**Procedência.** {livro.texto('proveniencia')}\n"
        "```\n" + valores_esperados(livro).strip() + "\n```\n",
        encoding="utf-8",
    )
    return "powerbi/VALORES-ESPERADOS.md"


def main(livro: Livro | None = None) -> int:
    livro = livro or Livro()
    print("Tabelas de apoio geradas:")
    for gerador in (gerar_correlacoes, gerar_areas, gerar_ajuste_no_periodo, gerar_cenario):
        try:
            print(f"  [ok] {gerador(livro)}")
        except FonteAusente as exc:
            print(f"  [--] {gerador.__name__}: {exc}")

    print(f"  [ok] {escrever_valores_esperados(livro)}")

    print("\nValores esperados no dashboard — confira cada um contra o arquivo montado.")
    print("Se algum não bater, a causa provável está em docs/POWERBI-IMPORT.md §1.")
    print(valores_esperados(livro))
    return 0
