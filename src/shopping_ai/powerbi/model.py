"""Emits the TMDL semantic model that mirrors the web dashboard.

The star is small on purpose: two dimensions (``lojas``, ``meses``) filtering three facts
(``metricas``, ``cenario``, ``validacao``), plus disconnected support tables for the PCA, the
leaderboard and the forecast. Every relationship is many-to-one and single-direction, so there is
never an ambiguous filter path.

Two decisions carried over from the previous model, because they were paid for:

* every CSV partition passes ``Encoding = 65001`` and culture ``"en-US"`` — without them a pt-BR
  Windows session turns ``1422.38`` into ``142238`` silently, and ``Março`` into ``MarÃ§o``, which
  empties every visual joined by name;
* ``meses`` exists to sort by ``mes_num`` — sorting by label is alphabetical and destroys the
  seasonal reading with a perfectly normal-looking chart.
"""

from __future__ import annotations

MONTH_LABELS = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]

#: Same shortening the web uses in the seasonality matrix (``eventShort`` in dashboard.tsx).
SHORT_EVENTS = {
    "Black Friday": "Black",
    "Dia das Mães": "Mães",
    "Dia dos Pais": "Pais",
    "Dia das Crianças": "Crianças",
    "Dia dos Namorados / Festas Juninas": "Nam./Jun.",
    "Férias de verão": "Férias",
    "Desconto de inverno": "Inverno",
    "Setembro de compras": "Setembro",
    "Sem evento especial": "Nenhum",
    "Carnaval": "Carnaval",
    "Páscoa": "Páscoa",
    "Natal": "Natal",
}

#: Same labels the web uses for PCA variables (``pcaLabel`` in dashboard.tsx), extended to the
#: variables this PCA actually has.
PCA_LABELS = {
    "rent_per_sqm": "Aluguel/m²",
    "sales_lag1": "Vendas do mês anterior",
    "visitor_flow_lag1": "Fluxo do mês anterior",
    "month_sin": "Sazonalidade (seno)",
    "month_cos": "Sazonalidade (cosseno)",
    "promotional_period": "Período promocional",
    "rent_increased": "Aluguel reajustado",
}

EVENT_GROUPS = {
    "seasonal": "Sazonal",
    "promotional": "Promocional",
    "commemorative": "Comemorativo",
    "regular": "Sem evento",
}

STORE_CATEGORIES = {
    "fashion_beauty": "Moda e beleza",
    "home_technology": "Casa e tecnologia",
    "leisure_sports": "Lazer e esporte",
    "food": "Alimentação",
}

MONEY = "\\R\\$ #,##0"
MONEY_CENTS = "\\R\\$ #,##0.00"
SIGNED_PCT = "+#,##0.0\\%;-#,##0.0\\%;0.0\\%"
INTEGER = "#,##0"
ONE_DECIMAL = "#,##0.0"
THREE_DECIMALS = "#,##0.000"

TABLE_ORDER = [
    "lojas",
    "meses",
    "metricas",
    "previsao",
    "cenario",
    "validacao",
    "modelos",
    "holdout",
    "pca_cargas",
    "pca_variancia",
    "pca_diagnostico",
]


def _m_if_chain(subject: str, mapping: dict[str, str], fallback: str) -> str:
    """An ``each if …`` chain over ``subject`` (``_`` in TransformColumns, ``[col]`` in AddColumn)."""
    branches = " else if ".join(
        f'{subject} = "{source}" then "{target}"' for source, target in mapping.items()
    )
    return f"each if {branches} else {fallback}"


def database_tmdl() -> str:
    return "database MallRevenue\n\tcompatibilityLevel: 1567\n"


def model_tmdl() -> str:
    order = ", ".join(f'"{name}"' for name in ["PastaDados", *TABLE_ORDER])
    refs = "\n".join(f"ref table {name}" for name in TABLE_ORDER)
    return (
        "/// Modelo semântico do Shopping Intelligence, espelho da visão executiva da aplicação web.\n"
        "/// Lê data/gold/ (a mesma camada que a API serve), artifacts/ e powerbi/dados_apoio/.\n"
        "/// Nunca data/raw/.\n"
        "model Model\n"
        "\tculture: pt-BR\n"
        "\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
        "\tdiscourageImplicitMeasures\n"
        "\tsourceQueryCulture: en-US\n"
        "\n"
        f"\tannotation PBI_QueryOrder = [{order}]\n"
        "\n"
        f"{refs}\n"
    )


def expressions_tmdl() -> str:
    return (
        "/// Raiz do repositório. É o único caminho a trocar para o projeto abrir noutra máquina —\n"
        "/// por isso é parâmetro e não literal dentro de cada partição.\n"
        'expression PastaDados = "E:\\Projetos\\Portifolio\\mall-revenue-challenge" '
        'meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
    )


def relationships_tmdl() -> str:
    pairs = [
        ("metricas", "loja_id", "lojas"),
        ("metricas", "mes_num", "meses"),
        ("cenario", "loja_id", "lojas"),
        ("cenario", "mes_num", "meses"),
        ("previsao", "loja_id", "lojas"),
        ("validacao", "loja_id", "lojas"),
        ("validacao", "mes_num", "meses"),
    ]
    # Sem comentário /// neste arquivo: doc-comment vira `description`, e relationship não a
    # aceita — o Desktop recusa abrir com "Property 'description' is unknown". A justificativa da
    # estrela fica aqui: toda relação é muitos-para-um fato → dimensão, sem ambiguidade; previsao
    # NÃO se relaciona a meses porque ela é o mês seguinte ao último observado, e filtrá-la pelo
    # mês selecionado noutro visual apagaria o cartão de previsão.
    blocks = []
    for fact, column, dimension in pairs:
        blocks.append(
            f"relationship {dimension}_para_{fact}_{column}\n"
            f"\tfromColumn: {fact}.{column}\n"
            f"\ttoColumn: {dimension}.{column}"
        )
    return "\n\n".join(blocks) + "\n"


def _table(name: str, doc: list[str], body: list[str], partition: str) -> str:
    lines = [f"/// {line}" for line in doc]
    lines.append(f"table {name}")
    lines.append("")
    lines.extend(body)
    lines.append(f"\tpartition {name} = m")
    lines.append("\t\tmode: import")
    lines.append("\t\tsource =")
    for raw in partition.strip("\n").split("\n"):
        lines.append(f"\t\t\t{raw}" if raw else "")
    return "\n".join(lines) + "\n"


def _column(
    name: str,
    data_type: str,
    *,
    source: str | None = None,
    format_string: str | None = None,
    sort_by: str | None = None,
    hidden: bool = False,
    doc: str | None = None,
) -> list[str]:
    lines = []
    if doc:
        lines.append(f"\t/// {doc}")
    lines.append(f"\tcolumn {name}")
    lines.append(f"\t\tdataType: {data_type}")
    if hidden:
        lines.append("\t\tisHidden")
    lines.append("\t\tsummarizeBy: none")
    lines.append(f"\t\tsourceColumn: {source or name}")
    if sort_by:
        lines.append(f"\t\tsortByColumn: {sort_by}")
    if format_string:
        lines.append(f"\t\tformatString: {format_string}")
    lines.append("")
    return lines


def _measure(
    name: str, expression: str, *, format_string: str | None = None, doc: list[str] | None = None
) -> list[str]:
    lines = [f"\t/// {line}" for line in doc or []]
    expression_lines = expression.strip("\n").split("\n")
    if len(expression_lines) == 1:
        lines.append(f"\tmeasure '{name}' = {expression_lines[0]}")
    else:
        lines.append(f"\tmeasure '{name}' =")
        lines.extend(f"\t\t\t{line}" for line in expression_lines)
    if format_string:
        lines.append(f"\t\tformatString: {format_string}")
    lines.append("")
    return lines


def _csv_partition(relative_path: str, columns: int, types: list[tuple[str, str]]) -> str:
    typed = ", ".join("{" + f'"{name}", {kind}' + "}" for name, kind in types)
    return f"""
let
    Caminho = PastaDados & "\\{relative_path}",
    Fonte = Csv.Document(
        File.Contents(Caminho),
        [Delimiter = ",", Columns = {columns}, Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Cabecalho = Table.PromoteHeaders(Fonte, [PromoteAllScalars = true]),
    // O "en-US" fixa a cultura da conversão. Sem ele, num Windows pt-BR o ponto decimal vira
    // separador de milhar e a coluna inteira erra por 100×, sem erro e sem aviso. NÃO REMOVER.
    Tipado = Table.TransformColumnTypes(
        Cabecalho,
        {{{typed}}},
        "en-US"
    )
in
    Tipado
""".replace("    ", "\t")


def lojas_tmdl() -> str:
    categoria = _m_if_chain("_", STORE_CATEGORIES, '"Outros"')
    partition = f"""
let
    Fonte = Parquet.Document(File.Contents(PastaDados & "\\data\\gold\\dashboard_metrics.parquet")),
    Selecionado = Table.SelectColumns(Fonte, {{"store_id", "store_name", "store_category"}}),
    Distinto = Table.Distinct(Selecionado),
    Renomeado = Table.RenameColumns(
        Distinto,
        {{{{"store_id", "loja_id"}}, {{"store_name", "loja"}}, {{"store_category", "categoria"}}}}
    ),
    Traduzido = Table.TransformColumns(Renomeado, {{{{"categoria", {categoria}, type text}}}})
in
    Traduzido
""".replace("    ", "\t")
    body = [
        *_column("loja_id", "string", hidden=True),
        *_column("loja", "string"),
        *_column("categoria", "string"),
    ]
    return _table(
        "lojas",
        [
            "Dimensão de loja, distinta da própria camada Gold — nenhum atributo digitado à mão.",
        ],
        body,
        partition,
    )


def meses_tmdl() -> str:
    labels = ", ".join(f'"{label}"' for label in MONTH_LABELS)
    short_fields = ", ".join(
        f'#"{event}" = "{short}"' for event, short in SHORT_EVENTS.items()
    )
    partition = f"""
let
    Fonte = Parquet.Document(File.Contents(PastaDados & "\\data\\gold\\dashboard_metrics.parquet")),
    Meses = Table.Distinct(Table.SelectColumns(Fonte, {{"month_number", "month_name", "event_name"}})),
    Renomeado = Table.RenameColumns(
        Meses,
        {{{{"month_number", "mes_num"}}, {{"month_name", "mes_nome"}}, {{"event_name", "evento"}}}}
    ),
    Rotulos = {{{labels}}},
    ComRotulo = Table.AddColumn(Renomeado, "rotulo", each Rotulos{{[mes_num] - 1}}, type text),
    ComTrimestre = Table.AddColumn(
        ComRotulo, "trimestre", each "T" & Text.From(Number.RoundUp([mes_num] / 3)), type text
    ),
    Curtos = [{short_fields}],
    ComCurto = Table.AddColumn(
        ComTrimestre, "evento_curto", each Record.FieldOrDefault(Curtos, [evento], [evento]), type text
    ),
    ComProjecao = Table.InsertRows(
        ComCurto,
        Table.RowCount(ComCurto),
        {{[
            mes_num = 13,
            mes_nome = "Previsão",
            evento = "Previsão do modelo",
            rotulo = "Jan +1",
            trimestre = "T1",
            evento_curto = "Prev."
        ]}}
    ),
    Tipado = Table.TransformColumnTypes(ComProjecao, {{{{"mes_num", Int64.Type}}}}, "en-US")
in
    Tipado
""".replace("    ", "\t")
    body = [
        *_column(
            "mes_num",
            "int64",
            doc="1..13. O 13 é o mês projetado — existe para o eixo da linha do tempo continuar "
            "um passo além de Dezembro, como na web.",
        ),
        *_column("mes_nome", "string", sort_by="mes_num"),
        *_column(
            "rotulo",
            "string",
            sort_by="mes_num",
            doc="Ordenar por mes_num: por rótulo é alfabético e destrói a leitura sazonal.",
        ),
        *_column(
            "evento",
            "string",
            sort_by="mes_num",
            doc="Evento e mês são a MESMA variável — 12 eventos para 12 meses. Um visual "
            '"vendas por evento" descreve o mês, não o efeito do evento.',
        ),
        *_column("evento_curto", "string", sort_by="mes_num"),
        *_column(
            "trimestre",
            "string",
            doc='"Jan +1" conta como T1 do ciclo seguinte — deixá-lo nulo poria um "(Em branco)" '
            "no slicer, e o filtro de trimestre não alcança a previsão de qualquer forma.",
        ),
    ]
    return _table(
        "meses",
        [
            "Dimensão de mês derivada da própria Gold (12 linhas) mais a linha 13 da projeção.",
            "NÃO é tabela de calendário: não há data de verdade e o ciclo é único — sem time",
            "intelligence, porque não existe período anterior.",
        ],
        body,
        partition,
    )


def metricas_tmdl() -> str:
    grupo = _m_if_chain("_", EVENT_GROUPS, '"Sem evento"')
    partition = f"""
let
    Fonte = Parquet.Document(File.Contents(PastaDados & "\\data\\gold\\dashboard_metrics.parquet")),
    Selecionado = Table.SelectColumns(
        Fonte,
        {{"store_id", "month_number", "event_group", "sales_per_sqm", "rent_per_sqm", "visitor_flow_thousands"}}
    ),
    Renomeado = Table.RenameColumns(
        Selecionado,
        {{
            {{"store_id", "loja_id"}},
            {{"month_number", "mes_num"}},
            {{"event_group", "grupo_evento"}},
            {{"sales_per_sqm", "vendas_m2"}},
            {{"rent_per_sqm", "aluguel_m2"}},
            {{"visitor_flow_thousands", "fluxo_mil"}}
        }}
    ),
    Traduzido = Table.TransformColumns(Renomeado, {{{{"grupo_evento", {grupo}, type text}}}})
in
    Traduzido
""".replace("    ", "\t")
    body = [
        *_column("loja_id", "string", hidden=True),
        *_column("mes_num", "int64", hidden=True),
        *_column("grupo_evento", "string"),
        *_column("vendas_m2", "double", format_string=MONEY_CENTS),
        *_column("aluguel_m2", "double", format_string=MONEY_CENTS),
        *_column("fluxo_mil", "double", format_string=ONE_DECIMAL),
        *_measure("Vendas por m2 media", "AVERAGE ( metricas[vendas_m2] )", format_string=MONEY),
        *_measure("Aluguel por m2 medio", "AVERAGE ( metricas[aluguel_m2] )", format_string=MONEY),
        *_measure(
            "Fluxo registrado (mil)",
            "SUM ( metricas[fluxo_mil] )",
            format_string=ONE_DECIMAL,
            doc=[
                'É a soma dos REGISTROS loja-mês no contexto — o mesmo número do cartão "Fluxo',
                'registrado" da web. Não é visitante distinto: quem entra no shopping visita mais',
                "de uma loja, e o título carrega a palavra registrado por isso.",
            ],
        ),
        *_measure("Fluxo medio (mil)", "AVERAGE ( metricas[fluxo_mil] )", format_string=ONE_DECIMAL),
        *_measure("Registros no contexto", "COUNTROWS ( metricas )", format_string=INTEGER),
        *_measure(
            "Lojas no contexto", "DISTINCTCOUNT ( metricas[loja_id] )", format_string=INTEGER
        ),
        *_measure(
            "Nota registros",
            'FORMAT ( [Lojas no contexto], "0" ) & " loja(s) distinta(s) após os filtros"',
        ),
        *_measure(
            "Indice sazonal de vendas",
            """
VAR base = CALCULATE ( [Vendas por m2 media], REMOVEFILTERS ( meses ) )
RETURN ROUND ( 100 * DIVIDE ( [Vendas por m2 media], base ), 0 )
""",
            format_string=INTEGER,
            doc=[
                "REMOVEFILTERS devolve a base anual mesmo dentro de um visual filtrado por mês.",
                "Sem ele cada mês se divide por si mesmo e o índice vira 100 na linha inteira.",
            ],
        ),
        *_measure(
            "Indice sazonal de fluxo",
            """
VAR base =
    CALCULATE (
        AVERAGEX ( VALUES ( meses[mes_num] ), [Fluxo registrado (mil)] ),
        REMOVEFILTERS ( meses )
    )
RETURN ROUND ( 100 * DIVIDE ( [Fluxo registrado (mil)], base ), 0 )
""".replace("    ", "\t"),
            format_string=INTEGER,
        ),
        *_measure("Evento no mes", "SELECTEDVALUE ( meses[evento_curto] )"),
        *_measure(
            "Vendas vs media do contexto pct",
            """
VAR geral = CALCULATE ( [Vendas por m2 media], REMOVEFILTERS ( lojas ) )
RETURN 100 * DIVIDE ( [Vendas por m2 media] - geral, geral )
""",
            format_string=SIGNED_PCT,
            doc=["A média de referência ignora só o filtro de loja; mês e evento continuam valendo."],
        ),
        *_measure(
            "Variacao mensal de vendas pct",
            """
VAR m = MAX ( metricas[mes_num] )
VAR atual = CALCULATE ( [Vendas por m2 media], REMOVEFILTERS ( meses ), metricas[mes_num] = m )
VAR anterior = CALCULATE ( [Vendas por m2 media], REMOVEFILTERS ( meses ), metricas[mes_num] = m - 1 )
RETURN IF ( NOT ISBLANK ( atual ) && NOT ISBLANK ( anterior ), 100 * DIVIDE ( atual - anterior, anterior ) )
""",
            format_string=SIGNED_PCT,
            doc=["Último mês do contexto contra o anterior — o mesmo delta das notas dos KPIs da web."],
        ),
        *_measure(
            "Variacao mensal de aluguel pct",
            """
VAR m = MAX ( metricas[mes_num] )
VAR atual = CALCULATE ( [Aluguel por m2 medio], REMOVEFILTERS ( meses ), metricas[mes_num] = m )
VAR anterior = CALCULATE ( [Aluguel por m2 medio], REMOVEFILTERS ( meses ), metricas[mes_num] = m - 1 )
RETURN IF ( NOT ISBLANK ( atual ) && NOT ISBLANK ( anterior ), 100 * DIVIDE ( atual - anterior, anterior ) )
""",
            format_string=SIGNED_PCT,
        ),
        *_measure(
            "Variacao mensal de fluxo pct",
            """
VAR m = MAX ( metricas[mes_num] )
VAR atual = CALCULATE ( [Fluxo registrado (mil)], REMOVEFILTERS ( meses ), metricas[mes_num] = m )
VAR anterior = CALCULATE ( [Fluxo registrado (mil)], REMOVEFILTERS ( meses ), metricas[mes_num] = m - 1 )
RETURN IF ( NOT ISBLANK ( atual ) && NOT ISBLANK ( anterior ), 100 * DIVIDE ( atual - anterior, anterior ) )
""",
            format_string=SIGNED_PCT,
        ),
        *_measure(
            "Nota de vendas",
            """
VAR m = MAX ( metricas[mes_num] )
VAR variacao = [Variacao mensal de vendas pct]
VAR anterior = CALCULATE ( MAX ( meses[rotulo] ), REMOVEFILTERS ( meses ), meses[mes_num] = m - 1 )
RETURN
    IF (
        ISBLANK ( variacao ),
        "Sem período anterior no contexto",
        FORMAT ( variacao, "+0.0;-0.0" ) & "% vs " & anterior
    )
""".replace("    ", "\t"),
        ),
        *_measure(
            "Nota de aluguel",
            """
VAR m = MAX ( metricas[mes_num] )
VAR variacao = [Variacao mensal de aluguel pct]
VAR anterior = CALCULATE ( MAX ( meses[rotulo] ), REMOVEFILTERS ( meses ), meses[mes_num] = m - 1 )
RETURN
    IF (
        ISBLANK ( variacao ),
        "Sem período anterior no contexto",
        FORMAT ( variacao, "+0.0;-0.0" ) & "% vs " & anterior
    )
""".replace("    ", "\t"),
        ),
        *_measure(
            "Nota de fluxo",
            """
VAR m = MAX ( metricas[mes_num] )
VAR variacao = [Variacao mensal de fluxo pct]
VAR anterior = CALCULATE ( MAX ( meses[rotulo] ), REMOVEFILTERS ( meses ), meses[mes_num] = m - 1 )
RETURN
    IF (
        ISBLANK ( variacao ),
        "Sem período anterior no contexto",
        FORMAT ( variacao, "+0.0;-0.0" ) & "% vs " & anterior
    )
""".replace("    ", "\t"),
        ),
        *_measure(
            "Linha historico",
            "IF ( SELECTEDVALUE ( meses[mes_num] ) <= 12, [Vendas por m2 media] )",
            format_string=MONEY,
            doc=["Para a linha do tempo parar em Dezembro e a previsão continuar tracejada."],
        ),
    ]
    return _table(
        "metricas",
        [
            "Fato analítico: 10 lojas × 12 meses = 120 linhas de data/gold/dashboard_metrics.parquet —",
            "a MESMA camada que a API serve em /metrics/history. Parquet chega tipado; a armadilha de",
            "cultura só existe nas partições CSV.",
        ],
        body,
        partition,
    )


def previsao_tmdl() -> str:
    partition = _csv_partition(
        "powerbi\\dados_apoio\\previsao_proximo_mes.csv",
        8,
        [
            ("store_id", "type text"),
            ("store_name", "type text"),
            ("mes_alvo", "Int64.Type"),
            ("valor", "type number"),
            ("ic_baixo", "type number"),
            ("ic_alto", "type number"),
            ("fora_do_dominio", "Int64.Type"),
            ("model_version", "type text"),
        ],
    ).replace(
        "in\n\tTipado",
        'in\n\tTable.RenameColumns(Tipado, {{"store_id", "loja_id"}})',
    )
    body = [
        *_column("loja_id", "string", hidden=True),
        *_column("store_name", "string", hidden=True),
        *_column("mes_alvo", "int64", hidden=True),
        *_column("valor", "double", format_string=MONEY_CENTS),
        *_column("ic_baixo", "double", format_string=MONEY_CENTS),
        *_column("ic_alto", "double", format_string=MONEY_CENTS),
        *_column("fora_do_dominio", "int64", hidden=True),
        *_column("model_version", "string", hidden=True),
        *_measure("Previsao proximo mes", "AVERAGE ( previsao[valor] )", format_string=MONEY),
        *_measure(
            "Previsao IC95",
            """
"IC95 " & FORMAT ( AVERAGE ( previsao[ic_baixo] ), "\\R\\$ #,##0" ) & "–"
    & FORMAT ( AVERAGE ( previsao[ic_alto] ), "\\R\\$ #,##0" )
    & IF ( MAX ( previsao[fora_do_dominio] ) = 1, " · fora do domínio", "" )
""".replace("    ", "\t"),
        ),
        *_measure(
            "Linha previsao",
            """
VAR m = SELECTEDVALUE ( meses[mes_num] )
RETURN SWITCH ( TRUE (), m = 12, [Vendas por m2 media], m = 13, [Previsao proximo mes] )
""",
            format_string=MONEY,
            doc=[
                "Repete Dezembro para o traço pontilhado nascer colado no histórico, como na web.",
            ],
        ),
    ]
    return _table(
        "previsao",
        [
            "Uma linha por loja: o mês seguinte ao último observado, calculado pelo MESMO",
            "PredictionService que a API usa (shopping powerbi export). Nenhum coeficiente é",
            "digitado em DAX: copiar o modelo para cá criaria uma segunda fonte que envelhece.",
        ],
        body,
        partition,
    )


def cenario_tmdl() -> str:
    partition = _csv_partition(
        "powerbi\\dados_apoio\\cenario_fluxo.csv",
        8,
        [
            ("store_id", "type text"),
            ("month_number", "Int64.Type"),
            ("variacao_pct", "Int64.Type"),
            ("valor_base", "type number"),
            ("valor_cenario", "type number"),
            ("diferenca_abs", "type number"),
            ("diferenca_pct", "type number"),
            ("fora_do_dominio", "Int64.Type"),
        ],
    ).replace(
        "in\n\tTipado",
        'in\n\tTable.RenameColumns(Tipado, {{"store_id", "loja_id"}, {"month_number", "mes_num"}})',
    )
    body = [
        *_column("loja_id", "string", hidden=True),
        *_column("mes_num", "int64", hidden=True),
        *_column("variacao_pct", "int64", format_string="+#,##0\\%;-#,##0\\%;0\\%"),
        *_column("valor_base", "double", format_string=MONEY_CENTS),
        *_column("valor_cenario", "double", format_string=MONEY_CENTS),
        *_column("diferenca_abs", "double", format_string=MONEY_CENTS),
        *_column("diferenca_pct", "double", format_string=SIGNED_PCT),
        *_column("fora_do_dominio", "int64", hidden=True),
        *_measure(
            "Cenario diferenca pct",
            """
IF ( HASONEVALUE ( cenario[variacao_pct] ), AVERAGE ( cenario[diferenca_pct] ) )
""",
            format_string=SIGNED_PCT,
            doc=[
                "Em branco até existir UMA variação selecionada — nenhum impacto aparece antes",
                "de uma escolha, como na web nenhum aparece antes de consultar a API.",
            ],
        ),
        *_measure(
            "Cenario diferenca abs",
            "IF ( HASONEVALUE ( cenario[variacao_pct] ), AVERAGE ( cenario[diferenca_abs] ) )",
            format_string=MONEY,
        ),
        *_measure(
            "Cenario diferenca pct texto",
            """
VAR valor = [Cenario diferenca pct]
RETURN IF ( ISBLANK ( valor ), "—", FORMAT ( valor, "+0.0;-0.0" ) & "%" )
""",
            doc=[
                'O cartão mostra "—" em vez do "(Em branco)" do Power BI enquanto nenhuma',
                "variação está selecionada — mesma postura da web, sem parecer visual quebrado.",
            ],
        ),
        *_measure(
            "Cenario diferenca abs texto",
            """
VAR valor = [Cenario diferenca abs]
RETURN IF ( ISBLANK ( valor ), "—", FORMAT ( valor, "\\R\\$ #,##0" ) & "/m²" )
""",
        ),
        *_measure("Cenario base medio", "AVERAGE ( cenario[valor_base] )", format_string=MONEY),
        *_measure("Cenario valor medio", "AVERAGE ( cenario[valor_cenario] )", format_string=MONEY),
        *_measure(
            "Cenario resumo",
            """
IF (
    NOT HASONEVALUE ( cenario[variacao_pct] ),
    "Nenhum impacto é exibido antes de escolher a variação de fluxo.",
    FORMAT ( [Cenario base medio], "\\R\\$ #,##0" ) & " → "
        & FORMAT ( [Cenario valor medio], "\\R\\$ #,##0" ) & "/m² (média no contexto)"
)
""".replace("    ", "\t"),
        ),
    ]
    return _table(
        "cenario",
        [
            "Grade pré-computada do simulador: toda combinação (loja, mês, variação de fluxo em",
            "passos de 5pp entre -20% e +30%) que o painel pode exibir já é uma linha — um slicer",
            "não chama modelo. O nowcast condicional é linear no fluxo, então os passos descrevem",
            "a mesma reta que o slider contínuo da web.",
        ],
        body,
        partition,
    )


def validacao_tmdl() -> str:
    partition = """
let
    Fonte = Parquet.Document(
        File.Contents(PastaDados & "\\artifacts\\models\\validation_predictions.parquet")
    ),
    Selecionado = Table.SelectColumns(
        Fonte,
        {"store_id", "month_number", "sales_per_sqm", "prediction", "residual", "model"}
    ),
    Renomeado = Table.RenameColumns(
        Selecionado,
        {
            {"store_id", "loja_id"},
            {"month_number", "mes_num"},
            {"sales_per_sqm", "observado"},
            {"prediction", "previsto"},
            {"residual", "residuo"},
            {"model", "modelo"}
        }
    )
in
    Renomeado
""".replace("    ", "\t")
    champion = "CONCATENATEX ( TOPN ( 1, ALL ( modelos ), modelos[mae], ASC ), modelos[modelo] )"
    body = [
        *_column("loja_id", "string", hidden=True),
        *_column("mes_num", "int64", hidden=True),
        *_column("observado", "double", format_string=MONEY_CENTS),
        *_column("previsto", "double", format_string=MONEY_CENTS),
        *_column("residuo", "double", format_string=MONEY_CENTS),
        *_column("modelo", "string"),
        *_measure(
            "Observado (campeao)",
            f"""
VAR campeao = {champion}
RETURN CALCULATE ( AVERAGE ( validacao[observado] ), validacao[modelo] = campeao )
""",
            format_string=MONEY,
            doc=[
                "O campeão vem de TOPN sobre o leaderboard, nunca de um nome digitado: trocar o",
                "modelo publicado não pode exigir lembrar de editar uma medida.",
            ],
        ),
        *_measure(
            "Previsto (campeao)",
            f"""
VAR campeao = {champion}
RETURN CALCULATE ( AVERAGE ( validacao[previsto] ), validacao[modelo] = campeao )
""",
            format_string=MONEY,
        ),
        *_measure(
            "Residuo absoluto medio (campeao)",
            f"""
VAR campeao = {champion}
RETURN CALCULATE ( AVERAGEX ( validacao, ABS ( validacao[residuo] ) ), validacao[modelo] = campeao )
""",
            format_string=MONEY,
        ),
    ]
    return _table(
        "validacao",
        [
            "Previsões out-of-fold do rolling origin (abril a setembro), todas as candidatas.",
            "Outubro a dezembro ficam reservados à avaliação temporal final e não estão aqui.",
        ],
        body,
        partition,
    )


def modelos_tmdl() -> str:
    partition = """
let
    Caminho = PastaDados & "\\artifacts\\models\\model_leaderboard.csv",
    Fonte = Csv.Document(
        File.Contents(Caminho),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Cabecalho = Table.PromoteHeaders(Fonte, [PromoteAllScalars = true]),
    // Seleção por NOME, não por contagem de colunas: o leaderboard ganha métricas com o tempo
    // e cada coluna nova não pode quebrar esta consulta.
    Selecionado = Table.SelectColumns(
        Cabecalho,
        {
            "model", "mae", "mae_ci_low", "mae_ci_high",
            "rmse", "rmse_ci_low", "rmse_ci_high",
            "unseen_history_rmse", "cold_start_rmse"
        }
    ),
    Tipado = Table.TransformColumnTypes(
        Selecionado,
        {
            {"model", type text}, {"mae", type number},
            {"mae_ci_low", type number}, {"mae_ci_high", type number},
            {"rmse", type number}, {"rmse_ci_low", type number}, {"rmse_ci_high", type number},
            {"unseen_history_rmse", type number}, {"cold_start_rmse", type number}
        },
        "en-US"
    ),
    Renomeado = Table.RenameColumns(Tipado, {{"model", "modelo"}})
in
    Renomeado
""".replace("    ", "\t")
    champion_row = "TOPN ( 1, ALL ( modelos ), modelos[mae], ASC )"
    body = [
        *_column("modelo", "string"),
        *_column("mae", "double", format_string=MONEY_CENTS),
        *_column("mae_ci_low", "double", format_string=MONEY_CENTS),
        *_column("mae_ci_high", "double", format_string=MONEY_CENTS),
        *_column("rmse", "double", format_string=MONEY_CENTS),
        *_column("rmse_ci_low", "double", format_string=MONEY_CENTS),
        *_column("rmse_ci_high", "double", format_string=MONEY_CENTS),
        *_column("unseen_history_rmse", "double", format_string=MONEY_CENTS),
        *_column("cold_start_rmse", "double", format_string=MONEY_CENTS),
        *_measure(
            "MAE do campeao",
            "MIN ( modelos[mae] )",
            format_string=MONEY,
            doc=["O campeão é o menor MAE do leaderboard — a mesma regra da web (primeira linha)."],
        ),
        *_measure(
            "Campeao",
            f"CONCATENATEX ( {champion_row}, SUBSTITUTE ( modelos[modelo], \"_\", \" \" ) )",
        ),
        *_measure("Nota do campeao", '"Modelo: " & [Campeao]'),
        *_measure(
            "Intervalo do MAE",
            f"""
VAR campeao = {champion_row}
RETURN
    FORMAT ( MINX ( campeao, modelos[mae_ci_low] ), "\\R\\$ #,##0" )
        & " – " & FORMAT ( MINX ( campeao, modelos[mae_ci_high] ), "\\R\\$ #,##0" )
""".replace("    ", "\t"),
            doc=['Sem prefixo: o rótulo do cartão já diz "Incerteza" e o texto longo truncava.'],
        ),
    ]
    return _table(
        "modelos",
        [
            "Leaderboard da validação rolling origin, direto de artifacts/models/ — o mesmo CSV",
            "que a API serve em /models/leaderboard. Fica SEM relacionamento: compara modelos,",
            "não lojas nem meses.",
        ],
        body,
        partition,
    )


def holdout_tmdl() -> str:
    partition = _csv_partition(
        "powerbi\\dados_apoio\\holdout_final.csv",
        8,
        [
            ("modelo", "type text"),
            ("estrategia", "type text"),
            ("mae", "type number"),
            ("rmse", "type number"),
            ("r2", "type number"),
            ("smape", "type number"),
            ("vies", "type number"),
            ("cobertura_residual", "type number"),
        ],
    )
    body = [
        *_column("modelo", "string"),
        *_column("estrategia", "string"),
        *_column("mae", "double", format_string=MONEY_CENTS),
        *_column("rmse", "double", format_string=MONEY_CENTS),
        *_column("r2", "double", format_string=THREE_DECIMALS),
        *_column("smape", "double", format_string=THREE_DECIMALS),
        *_column("vies", "double", format_string=MONEY_CENTS),
        *_column("cobertura_residual", "double", format_string=THREE_DECIMALS),
        *_measure(
            "MAE do holdout",
            "MAX ( 'holdout'[mae] )",
            format_string=MONEY,
            doc=[
                "Outubro–dezembro nunca entrou na seleção; este é o número honesto de manchete.",
                "O MAE das janelas de seleção vira nota de rodapé do cartão.",
                "As aspas em 'holdout' são obrigatórias: HOLDOUT é palavra reservada do DAX",
                "nas engines recentes e sem elas o modelo falha com Missing_References.",
            ],
        ),
        *_measure(
            "Nota do holdout",
            """
VAR modelo_holdout = MAX ( 'holdout'[modelo] )
VAR mae_selecao =
    CALCULATE ( MIN ( modelos[mae] ), modelos[modelo] = modelo_holdout )
RETURN
    "Seleção: " & FORMAT ( mae_selecao, "\\R\\$ #,##0" )
        & " · " & SUBSTITUTE ( modelo_holdout, "_", " " )
""".replace("    ", "\t"),
            doc=[
                "O MAE de seleção vem do MESMO modelo avaliado no holdout (holdout[modelo]),",
                "não do menor MAE do leaderboard — se o campeão mudar, a nota não mistura modelos.",
            ],
        ),
    ]
    return _table(
        "holdout",
        [
            "Uma linha: métricas do campeão no holdout final (out–dez), extraídas de",
            "artifacts/models/champion_metadata.json por shopping powerbi export — o número",
            "exibido nunca é digitado.",
        ],
        body,
        partition,
    )


def pca_cargas_tmdl() -> str:
    rotulo = _m_if_chain("[variable]", PCA_LABELS, "[variable]")
    partition = f"""
let
    Caminho = PastaDados & "\\artifacts\\pca\\loadings.csv",
    Fonte = Csv.Document(
        File.Contents(Caminho),
        [Delimiter = ",", Columns = 8, Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Cabecalho = Table.PromoteHeaders(Fonte, [PromoteAllScalars = true]),
    Tipado = Table.TransformColumnTypes(
        Cabecalho,
        {{
            {{"variable", type text}},
            {{"PC1", type number}}, {{"PC2", type number}}, {{"PC3", type number}},
            {{"PC4", type number}}, {{"PC5", type number}}, {{"PC6", type number}}, {{"PC7", type number}}
        }},
        "en-US"
    ),
    ComRotulo = Table.AddColumn(Tipado, "rotulo", {rotulo}, type text)
in
    ComRotulo
""".replace("    ", "\t")
    body = [
        *_column("variable", "string", hidden=True),
        *_column("rotulo", "string"),
        *_column("PC1", "double", format_string=THREE_DECIMALS),
        *_column("PC2", "double", format_string=THREE_DECIMALS),
        *_column("PC3", "double", format_string=THREE_DECIMALS),
        *_column("PC4", "double", hidden=True),
        *_column("PC5", "double", hidden=True),
        *_column("PC6", "double", hidden=True),
        *_column("PC7", "double", hidden=True),
        *_measure("Carga em PC1", "AVERAGE ( pca_cargas[PC1] )", format_string=THREE_DECIMALS),
        *_measure(
            "Carga em PC1 (abs)",
            "ABS ( AVERAGE ( pca_cargas[PC1] ) )",
            format_string=THREE_DECIMALS,
            doc=["Só para ordenar o painel por |carga|, como a web — o sinal enterra o seno."],
        ),
        *_measure("Carga em PC2", "AVERAGE ( pca_cargas[PC2] )", format_string=THREE_DECIMALS),
        *_measure(
            "Carga em PC2 (abs)",
            "ABS ( AVERAGE ( pca_cargas[PC2] ) )",
            format_string=THREE_DECIMALS,
        ),
    ]
    return _table(
        "pca_cargas",
        [
            "Cargas do PCA calculadas em Python (shopping analytics), não em DAX: uma segunda",
            "implementação seria uma segunda chance de discordar do relatório. Sem relacionamento.",
        ],
        body,
        partition,
    )


def pca_variancia_tmdl() -> str:
    partition = _csv_partition(
        "artifacts\\pca\\explained_variance.csv",
        3,
        [
            ("component", "type text"),
            ("explained_variance_ratio", "type number"),
            ("cumulative_variance_ratio", "type number"),
        ],
    ).replace(
        "in\n\tTipado",
        'in\n\tTable.RenameColumns(Tipado, {{"component", "componente"}, '
        '{"explained_variance_ratio", "individual"}, {"cumulative_variance_ratio", "acumulada"}})',
    )
    body = [
        *_column("componente", "string"),
        *_column("individual", "double", format_string=THREE_DECIMALS),
        *_column("acumulada", "double", format_string=THREE_DECIMALS),
        *_measure(
            "Variancia individual pct",
            "100 * AVERAGE ( pca_variancia[individual] )",
            format_string=ONE_DECIMAL,
        ),
        *_measure(
            "Variancia acumulada pct",
            "100 * AVERAGE ( pca_variancia[acumulada] )",
            format_string=ONE_DECIMAL,
        ),
        *_measure(
            "Variancia PC1 pct",
            'CALCULATE ( [Variancia individual pct], pca_variancia[componente] = "PC1" )',
            format_string=ONE_DECIMAL,
        ),
    ]
    return _table(
        "pca_variancia",
        ["Variância explicada por componente, de artifacts/pca/. Sem relacionamento."],
        body,
        partition,
    )


def pca_diagnostico_tmdl() -> str:
    partition = _csv_partition(
        "powerbi\\dados_apoio\\pca_diagnosticos.csv",
        5,
        [
            ("kmo", "type number"),
            ("bartlett_estatistica", "type number"),
            ("bartlett_p", "type number"),
            ("observacoes", "Int64.Type"),
            ("interpretacao", "type text"),
        ],
    )
    body = [
        *_column("kmo", "double", format_string=THREE_DECIMALS),
        *_column("bartlett_estatistica", "double", format_string=ONE_DECIMAL),
        *_column("bartlett_p", "double", format_string="0.00E+00"),
        *_column("observacoes", "int64", format_string=INTEGER),
        *_column("interpretacao", "string"),
        *_measure("KMO global", "MAX ( pca_diagnostico[kmo] )", format_string=THREE_DECIMALS),
        *_measure(
            "Bartlett p-valor", "MAX ( pca_diagnostico[bartlett_p] )", format_string="0.00E+00"
        ),
        *_measure("Observacoes do PCA", "MAX ( pca_diagnostico[observacoes] )", format_string=INTEGER),
        *_measure("Interpretacao do PCA", "MAX ( pca_diagnostico[interpretacao] )"),
    ]
    return _table(
        "pca_diagnostico",
        [
            "Uma linha: KMO, Bartlett e a interpretação, extraídos de artifacts/pca/pca_config.json",
            "por shopping powerbi export — o número exibido nunca é digitado.",
        ],
        body,
        partition,
    )


def tables() -> dict[str, str]:
    emitted = {
        "lojas": lojas_tmdl(),
        "meses": meses_tmdl(),
        "metricas": metricas_tmdl(),
        "previsao": previsao_tmdl(),
        "cenario": cenario_tmdl(),
        "validacao": validacao_tmdl(),
        "modelos": modelos_tmdl(),
        "holdout": holdout_tmdl(),
        "pca_cargas": pca_cargas_tmdl(),
        "pca_variancia": pca_variancia_tmdl(),
        "pca_diagnostico": pca_diagnostico_tmdl(),
    }
    # Uma tabela emitida mas fora de TABLE_ORDER não entra nos `ref table` do model.tmdl e o
    # Desktop não a carrega — o visual quebra com "sintaxe incorreta" sem nenhum erro de build.
    divergentes = set(emitted) ^ set(TABLE_ORDER)
    if divergentes:
        raise ValueError(
            f"tables() e TABLE_ORDER divergem em {sorted(divergentes)}; "
            "toda tabela nova precisa entrar nos dois."
        )
    return emitted
