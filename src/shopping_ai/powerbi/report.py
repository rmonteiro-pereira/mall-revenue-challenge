"""Emits the PBIR report: three pages mirroring the web application.

Page 1 is the executive view — navy sidebar with slicers, six KPIs, the monthly line with the
dashed forecast, store ranking, seasonality matrix, the pre-computed simulation panel. Pages 2
and 3 mirror ``/pca``+``/analytics`` and ``/models``+``/simulator``.

Everything here is JSON that has to agree with the TMDL about table, column and measure names —
which is why it is emitted by code and checked by ``verify.py``, never edited by hand.
"""

from __future__ import annotations

from typing import Any

VISUAL_SCHEMA = (
    "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
    "visualContainer/1.0.0/schema.json"
)
PAGE_SCHEMA = (
    "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
    "page/1.0.0/schema.json"
)
PAGES_SCHEMA = (
    "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
    "pagesMetadata/1.0.0/schema.json"
)
REPORT_SCHEMA = (
    "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
    "report/1.0.0/schema.json"
)
VERSION_SCHEMA = (
    "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
    "versionMetadata/1.0.0/schema.json"
)

CANVAS_WIDTH = 1600
CANVAS_HEIGHT = 900

THEME_NAME = "ShoppingIntelligence.json"

#: A paleta da web (PIE_COLORS em dashboard.tsx), com os dois primeiros lugares reservados às
#: séries: histórico navy, previsão/acumulada teal. Seletores por série em combo são ignorados
#: por algumas versões do Desktop — o tema é o caminho que sempre aplica.
DATA_COLORS = [
    "#103F99",
    "#0AA4A1",
    "#123E7C",
    "#17648A",
    "#2AA7BD",
    "#7D8C66",
    "#6D86A9",
    "#8B6BA4",
    "#F06F4F",
    "#E89B4C",
]

SIDEBAR = "#082F61"
INK = "#0B2450"
SLATE = "#64748B"
CANVAS = "#F5F7FB"
WHITE = "#FFFFFF"
BLUE = "#103F99"
NAVY = "#103F78"
TEAL = "#079A9B"
TEAL_BAR = "#13A4A1"


def _expr(value: str) -> dict[str, Any]:
    return {"expr": {"Literal": {"Value": value}}}


def _s(text: str) -> dict[str, Any]:
    return _expr(f"'{text}'")


def _n(number: float | int) -> dict[str, Any]:
    return _expr(f"{number}D")


def _b(flag: bool) -> dict[str, Any]:
    return _expr("true" if flag else "false")


def _solid(color: str) -> dict[str, Any]:
    return {"solid": {"color": _s(color)}}


def _column(table: str, name: str) -> dict[str, Any]:
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def _measure(table: str, name: str) -> dict[str, Any]:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def _projection(field: dict[str, Any], table: str, name: str, display: str | None = None) -> dict[str, Any]:
    projection: dict[str, Any] = {
        "field": field,
        "queryRef": f"{table}.{name}",
        "nativeQueryRef": name,
    }
    if display:
        projection["displayName"] = display
    return projection


def _sort(field: dict[str, Any], direction: str = "Ascending") -> dict[str, Any]:
    return {"field": field, "direction": direction}


def _column_widths(pairs: list[tuple[str, int]]) -> list[dict[str, Any]]:
    """Larguras explícitas por coluna, como o Desktop grava ao arrastar o cabeçalho.

    Sem isso a tabela dimensiona pelo conteúdo e não preenche o tile — sobra um vão branco à
    direita. Vem sempre acompanhado de ``autoSizeColumnWidth: false`` no ``columnHeaders``.
    """
    return [
        {"selector": {"metadata": query_ref}, "properties": {"value": _n(width)}}
        for query_ref, width in pairs
    ]


def _table_objects(widths: list[tuple[str, int]], *, row_padding: int = 8) -> dict[str, Any]:
    # As larguras somam MENOS que o tile: o excedente vira a última coluna esticada, e a soma
    # justa (com o padding interno) produzia uma scrollbar horizontal de meia dúzia de pixels.
    # O row_padding dá respiro às tabelas altas; nas de tile baixo ele custa linhas visíveis.
    return {
        "columnHeaders": [
            {"properties": {"fontSize": _n(9), "autoSizeColumnWidth": _b(False)}}
        ],
        "values": [{"properties": {"fontSize": _n(9)}}],
        "total": [{"properties": {"totals": _b(False)}}],
        "grid": [{"properties": {"rowPadding": _n(row_padding)}}],
        "columnWidth": _column_widths(widths),
    }


def _title(text: str, subtitle: str | None = None) -> dict[str, Any]:
    container: dict[str, Any] = {
        "title": [
            {
                "properties": {
                    "show": _b(True),
                    "text": _s(text),
                    "fontSize": _n(12),
                    "bold": _b(True),
                    "fontColor": _solid(INK),
                }
            }
        ]
    }
    if subtitle:
        container["subTitle"] = [
            {
                "properties": {
                    "show": _b(True),
                    "text": _s(subtitle),
                    "fontSize": _n(9),
                    "fontColor": _solid(SLATE),
                }
            }
        ]
    return container


class _Page:
    """Accumulates visuals so every visual gets a stable, increasing z-order."""

    def __init__(self) -> None:
        self.visuals: dict[str, dict[str, Any]] = {}
        self._z = 0

    def add(
        self,
        name: str,
        x: int,
        y: int,
        width: int,
        height: int,
        visual_type: str,
        *,
        roles: dict[str, list[dict[str, Any]]] | None = None,
        sorts: list[dict[str, Any]] | None = None,
        objects: dict[str, Any] | None = None,
        container: dict[str, Any] | None = None,
        filter_config: dict[str, Any] | None = None,
    ) -> None:
        visual: dict[str, Any] = {"visualType": visual_type}
        if roles:
            query: dict[str, Any] = {
                "queryState": {role: {"projections": items} for role, items in roles.items()}
            }
            if sorts:
                query["sortDefinition"] = {"sort": sorts}
            visual["query"] = query
        if objects:
            visual["objects"] = objects
        if container:
            visual["visualContainerObjects"] = container
        entry: dict[str, Any] = {
            "$schema": VISUAL_SCHEMA,
            "name": name,
            "position": {"x": x, "y": y, "width": width, "height": height, "z": self._z},
            "visual": visual,
        }
        if filter_config:
            entry["filterConfig"] = filter_config
        self.visuals[name] = entry
        self._z += 1

    def textbox(
        self,
        name: str,
        x: int,
        y: int,
        width: int,
        height: int,
        paragraphs: list[dict[str, Any]],
        *,
        transparent: bool = False,
    ) -> None:
        container = (
            {"background": [{"properties": {"show": _b(False)}}]} if transparent else None
        )
        self.add(
            name,
            x,
            y,
            width,
            height,
            "textbox",
            objects={"general": [{"properties": {"paragraphs": paragraphs}}]},
            container=container,
        )

    def card(
        self,
        name: str,
        x: int,
        y: int,
        width: int,
        height: int,
        table: str,
        measure: str,
        *,
        title: str | None = None,
        size: int = 20,
        color: str = INK,
        wrap: bool = False,
    ) -> None:
        labels: dict[str, Any] = {
            "fontSize": _n(size),
            "labelDisplayUnits": _n(1),
            "color": _solid(color),
        }
        if wrap:
            labels["wordWrap"] = _b(True)
        self.add(
            name,
            x,
            y,
            width,
            height,
            "card",
            roles={"Values": [_projection(_measure(table, measure), table, measure)]},
            objects={
                "labels": [{"properties": labels}],
                "categoryLabels": [{"properties": {"show": _b(False)}}],
            },
            container=_title(title) if title else None,
        )

    def slicer(
        self,
        name: str,
        x: int,
        y: int,
        width: int,
        height: int,
        table: str,
        column: str,
        *,
        title: str,
        mode: str = "Dropdown",
        on_sidebar: bool = True,
        default_value: int | None = None,
    ) -> None:
        # Na sidebar o visual fica TRANSPARENTE sobre o navy, com texto branco — e os itens
        # ganham fundo navy próprio, senão o popup do dropdown vira branco-sobre-branco.
        # default_value é a SELEÇÃO persistida do slicer, que o Desktop guarda em
        # objects.general.filter — um filterConfig no visual só limitaria os itens exibidos,
        # sem selecionar nada, e as caixas do simulador abririam vazias.
        selection = None
        if default_value is not None:
            selection = {
                "filter": {
                    "Version": 2,
                    "From": [{"Name": "d", "Entity": table, "Type": 0}],
                    "Where": [
                        {
                            "Condition": {
                                "In": {
                                    "Expressions": [
                                        {
                                            "Column": {
                                                "Expression": {"SourceRef": {"Source": "d"}},
                                                "Property": column,
                                            }
                                        }
                                    ],
                                    "Values": [[{"Literal": {"Value": f"{default_value}L"}}]],
                                }
                            }
                        }
                    ],
                }
            }
        text = WHITE if on_sidebar else INK
        items: dict[str, Any] = {"fontColor": _solid(text)}
        if on_sidebar:
            items["background"] = _solid(SIDEBAR)
        container: dict[str, Any] = {
            "title": [
                {
                    "properties": {
                        "show": _b(True),
                        "text": _s(title),
                        "fontSize": _n(10),
                        "fontColor": _solid(text),
                    }
                }
            ]
        }
        if on_sidebar:
            container["background"] = [{"properties": {"show": _b(False)}}]
        self.add(
            name,
            x,
            y,
            width,
            height,
            "slicer",
            roles={"Values": [_projection(_column(table, column), table, column)]},
            objects={
                "data": [{"properties": {"mode": _s(mode)}}],
                "header": [{"properties": {"show": _b(False)}}],
                "items": [{"properties": items}],
                **({"general": [{"properties": {"filter": selection}}]} if selection else {}),
            },
            container=container,
        )

    def button(self, name: str, x: int, y: int, width: int, height: int, text: str, target: str) -> None:
        # Formato que o Desktop grava: o toggle "show" fica SEM selector (vale para o objeto), e
        # as propriedades por estado ficam COM selector {"id": "default"}. Tudo com selector não
        # liga o toggle; tudo sem selector é ignorado pelas propriedades por estado.
        self.add(
            name,
            x,
            y,
            width,
            height,
            "actionButton",
            objects={
                "text": [
                    {"properties": {"show": _b(True)}},
                    {
                        "selector": {"id": "default"},
                        "properties": {
                            "text": _s(text),
                            "fontColor": _solid(WHITE),
                            "fontSize": _n(10),
                        },
                    },
                ],
                "fill": [
                    {"properties": {"show": _b(True)}},
                    {
                        "selector": {"id": "default"},
                        "properties": {
                            "fillColor": _solid(NAVY),
                            "transparency": _n(0),
                        },
                    },
                ],
                "outline": [
                    {"properties": {"show": _b(False)}},
                    {"selector": {"id": "default"}, "properties": {"show": _b(False)}},
                ],
            },
            container={
                "visualLink": [
                    {
                        "properties": {
                            "show": _b(True),
                            "type": _s("PageNavigation"),
                            "navigationSection": _s(target),
                        }
                    }
                ]
            },
        )


def _run(text: str, *, size: int, bold: bool = False, color: str = INK) -> dict[str, Any]:
    style: dict[str, Any] = {"fontSize": f"{size}pt", "color": color}
    if bold:
        style["fontWeight"] = "bold"
    return {"value": text, "textStyle": style}


def _paragraph(*runs: dict[str, Any], align: str | None = None) -> dict[str, Any]:
    paragraph: dict[str, Any] = {"textRuns": list(runs)}
    if align:
        paragraph["horizontalTextAlignment"] = align
    return paragraph


def _sidebar(page: _Page, prefix: str, links: list[tuple[str, str]], button_y: int = 120) -> None:
    # O shape moderno tem estados como o botão: sem o selector {"id": "default"} a cor é
    # ignorada e o retângulo cai no azul do tema. As duas formas ficam emitidas — a que o
    # Desktop da vez entender, vence; ambas dizem navy.
    page.add(
        f"{prefix}Fundo",
        0,
        0,
        232,
        CANVAS_HEIGHT,
        "shape",
        objects={
            "shape": [{"properties": {"tileShape": _s("rectangle")}}],
            "fill": [
                {"properties": {"show": _b(True), "fillColor": _solid(SIDEBAR)}},
                {
                    "selector": {"id": "default"},
                    "properties": {"fillColor": _solid(SIDEBAR), "transparency": _n(0)},
                },
            ],
            "outline": [
                {"properties": {"show": _b(False)}},
                {"selector": {"id": "default"}, "properties": {"show": _b(False)}},
            ],
        },
    )
    page.textbox(
        f"{prefix}Marca",
        16,
        20,
        200,
        64,
        [
            _paragraph(_run("SHOPPING", size=14, bold=True, color=WHITE)),
            _paragraph(_run("INTELLIGENCE", size=14, bold=True, color=WHITE)),
        ],
        transparent=True,
    )
    for index, (label, target) in enumerate(links):
        page.button(
            f"{prefix}Botao{index + 1}", 16, button_y + index * 52, 200, 44, label, target
        )


def _header(page: _Page, prefix: str, title: str, subtitle: str) -> None:
    page.textbox(
        f"{prefix}Titulo",
        248,
        10,
        1030,
        64,
        [
            _paragraph(_run(title, size=19, bold=True, color=INK)),
            _paragraph(_run(subtitle, size=11, color=SLATE)),
        ],
    )
    page.textbox(
        f"{prefix}Fonte",
        1298,
        10,
        288,
        64,
        [
            _paragraph(_run("Período disponível: janeiro–dezembro", size=8, color=SLATE), align="right"),
            _paragraph(
                _run("Fonte: camada Gold · dashboard_metrics.parquet", size=8, color=SLATE),
                align="right",
            ),
            _paragraph(
                _run(
                    "Tudo em R$/m² — a base não traz a área por loja; evento e mês são a mesma variável",
                    size=8,
                    color=SLATE,
                ),
                align="right",
            ),
        ],
    )


def _page_definition(name: str, display_name: str) -> dict[str, Any]:
    return {
        "$schema": PAGE_SCHEMA,
        "name": name,
        "displayName": display_name,
        "displayOption": "FitToPage",
        "width": CANVAS_WIDTH,
        "height": CANVAS_HEIGHT,
        "objects": {
            "background": [{"properties": {"color": _solid(CANVAS), "transparency": _n(0)}}]
        },
    }


def _axis_fonts() -> dict[str, Any]:
    return {
        "categoryAxis": [{"properties": {"fontSize": _n(8)}}],
        "valueAxis": [{"properties": {"fontSize": _n(8)}}],
    }


def _visao_executiva() -> _Page:
    page = _Page()
    _sidebar(
        page,
        "p1",
        [("Estrutura · PCA", "estruturaPca"), ("Modelo e Cenário", "modeloCenario")],
        button_y=760,
    )
    page.textbox(
        "p1RotuloFiltros",
        16,
        96,
        200,
        30,
        [_paragraph(_run("FILTROS", size=11, bold=True, color=WHITE))],
        transparent=True,
    )
    page.slicer("p1SlicerLoja", 16, 132, 200, 64, "lojas", "loja", title="Loja")
    page.slicer("p1SlicerMes", 16, 204, 200, 64, "meses", "rotulo", title="Mês")
    page.slicer(
        "p1SlicerEvento",
        16,
        276,
        200,
        64,
        "metricas",
        "grupo_evento",
        title="Evento/Feriado",
    )
    page.slicer(
        "p1SlicerTrimestre", 16, 348, 200, 172, "meses", "trimestre", title="Trimestre", mode="Basic"
    )
    _header(
        page,
        "p1",
        "Shopping Intelligence | Visão Executiva",
        "Desempenho histórico, estrutura multivariada e modelo publicado",
    )

    kpis = [
        ("p1CardVendas", "metricas", "Vendas por m2 media", "Vendas/m² média", "Nota de vendas", "metricas"),
        ("p1CardAluguel", "metricas", "Aluguel por m2 medio", "Aluguel/m² médio", "Nota de aluguel", "metricas"),
        ("p1CardFluxo", "metricas", "Fluxo registrado (mil)", "Fluxo registrado (mil)", "Nota de fluxo", "metricas"),
        ("p1CardPrevisao", "previsao", "Previsao proximo mes", "Previsão · Jan +1", "Previsao IC95", "previsao"),
        ("p1CardRegistros", "metricas", "Registros no contexto", "Registros no contexto", "Nota registros", "metricas"),
        ("p1CardMae", "holdout", "MAE do holdout", "MAE holdout (out–dez)", "Nota do holdout", "holdout"),
    ]
    for index, (name, table, measure, label, note, note_table) in enumerate(kpis):
        x = 248 + index * 224
        page.card(name, x, 84, 212, 76, table, measure, title=label, size=18)
        page.card(
            name.replace("Card", "Nota"), x, 162, 212, 26, note_table, note, size=8, color=SLATE
        )

    page.add(
        "p1Linha",
        248,
        196,
        560,
        304,
        "lineChart",
        roles={
            "Category": [_projection(_column("meses", "rotulo"), "meses", "rotulo", "Mês")],
            "Y": [
                _projection(
                    _measure("metricas", "Linha historico"), "metricas", "Linha historico", "Histórico"
                ),
                _projection(
                    _measure("previsao", "Linha previsao"),
                    "previsao",
                    "Linha previsao",
                    "Previsão do modelo",
                ),
            ],
        },
        sorts=[_sort(_column("meses", "rotulo"))],
        objects={
            "dataPoint": [
                {"selector": {"metadata": "metricas.Linha historico"}, "properties": {"fill": _solid(BLUE)}},
                {"selector": {"metadata": "previsao.Linha previsao"}, "properties": {"fill": _solid(TEAL)}},
            ],
            "lineStyles": [
                {"properties": {"strokeWidth": _n(2)}},
                {
                    "selector": {"metadata": "previsao.Linha previsao"},
                    "properties": {"lineStyle": _s("dashed")},
                },
            ],
            "labels": [{"properties": {"show": _b(True), "fontSize": _n(8)}}],
            "legend": [{"properties": {"show": _b(True), "position": _s("Top"), "fontSize": _n(8)}}],
            **_axis_fonts(),
        },
        container=_title(
            "Vendas/m² por Mês",
            "Histórico até Dez · previsão posterior com fluxo e aluguel mantidos",
        ),
    )

    page.add(
        "p1Lojas",
        820,
        196,
        388,
        304,
        "clusteredColumnChart",
        roles={
            "Category": [_projection(_column("lojas", "loja"), "lojas", "loja", "Loja")],
            "Y": [
                _projection(
                    _measure("metricas", "Vendas por m2 media"),
                    "metricas",
                    "Vendas por m2 media",
                    "Vendas/m²",
                )
            ],
        },
        sorts=[_sort(_measure("metricas", "Vendas por m2 media"), "Descending")],
        objects={
            "dataPoint": [{"properties": {"fill": _solid(NAVY)}}],
            "labels": [{"properties": {"show": _b(True), "fontSize": _n(8)}}],
            "legend": [{"properties": {"show": _b(False)}}],
            **_axis_fonts(),
        },
        container=_title("Desempenho por Loja", "Média observada de vendas/m²"),
    )

    page.add(
        "p1Pca",
        1220,
        196,
        366,
        240,
        "clusteredBarChart",
        roles={
            "Category": [_projection(_column("pca_cargas", "rotulo"), "pca_cargas", "rotulo", "Variável")],
            "Y": [
                _projection(
                    _measure("pca_cargas", "Carga em PC1"), "pca_cargas", "Carga em PC1", "Carga em PC1"
                )
            ],
            # A medida absoluta entra como tooltip só para a ordenação ser por |carga|,
            # como na web — ordenar pelo valor com sinal enterra o seno (-0,817).
            "Tooltips": [
                _projection(
                    _measure("pca_cargas", "Carga em PC1 (abs)"),
                    "pca_cargas",
                    "Carga em PC1 (abs)",
                    "|carga|",
                )
            ],
        },
        sorts=[_sort(_measure("pca_cargas", "Carga em PC1 (abs)"), "Descending")],
        objects={
            "dataPoint": [{"properties": {"fill": _solid("#17648A")}}],
            "labels": [{"properties": {"show": _b(True), "fontSize": _n(8)}}],
            "legend": [{"properties": {"show": _b(False)}}],
            # Sem isso o eixo de categoria fica com ~25% da largura e trunca
            # "Aluguel reajustado" em "Aluguel reajust...".
            "categoryAxis": [{"properties": {"fontSize": _n(8), "maxMarginFactor": _n(45)}}],
            "valueAxis": [{"properties": {"fontSize": _n(8)}}],
        },
        container=_title("Leitura do PCA", "Cargas em PC1 · artifacts/pca/loadings.csv"),
    )

    page.slicer(
        "p1SimVariacao",
        1220,
        444,
        366,
        48,
        "cenario",
        "variacao_pct",
        title="Simulação · variação do fluxo (%)",
        on_sidebar=False,
        default_value=10,
    )
    page.card(
        "p1SimCard",
        1220,
        498,
        366,
        84,
        "cenario",
        "Cenario diferenca pct texto",
        title="Diferença prevista pelo modelo publicado",
        size=18,
        color=TEAL,
    )
    page.card("p1SimResumo", 1220, 588, 366, 38, "cenario", "Cenario resumo", size=9, color=SLATE, wrap=True)
    page.textbox(
        "p1SimNota",
        1220,
        632,
        366,
        30,
        [_paragraph(_run("Cenário associativo; não representa efeito causal.", size=8, color=SLATE))],
    )

    page.add(
        "p1ModeloPainel",
        1220,
        670,
        366,
        218,
        "multiRowCard",
        roles={
            "Values": [
                _projection(_measure("modelos", "Campeao"), "modelos", "Campeao", "Modelo publicado"),
                _projection(
                    _measure("holdout", "MAE do holdout"), "holdout", "MAE do holdout", "MAE holdout (out–dez)"
                ),
                _projection(
                    _measure("modelos", "MAE do campeao"), "modelos", "MAE do campeao", "MAE de seleção"
                ),
                _projection(
                    _measure("modelos", "Intervalo do MAE"), "modelos", "Intervalo do MAE", "Incerteza"
                ),
            ]
        },
        objects={
            "dataLabels": [{"properties": {"fontSize": _n(10)}}],
            "categoryLabels": [{"properties": {"fontSize": _n(8)}}],
        },
        container=_title("Modelo e Assistente", "O assistente com dados da API vive na aplicação web"),
    )

    page.add(
        "p1FluxoVendas",
        248,
        508,
        400,
        200,
        "lineClusteredColumnComboChart",
        roles={
            "Category": [_projection(_column("meses", "rotulo"), "meses", "rotulo", "Mês")],
            "Y": [
                _projection(
                    _measure("metricas", "Fluxo registrado (mil)"),
                    "metricas",
                    "Fluxo registrado (mil)",
                    "Fluxo (mil)",
                )
            ],
            "Y2": [
                _projection(
                    _measure("metricas", "Vendas por m2 media"),
                    "metricas",
                    "Vendas por m2 media",
                    "Vendas/m²",
                )
            ],
        },
        sorts=[_sort(_column("meses", "rotulo"))],
        objects={
            # Sem seletor de cor por série: em combo o Desktop os ignora e ainda dessincroniza a
            # legenda — o tema é quem colore. Labels desligados: com 24 pontos em 412px eles
            # cobriam a linha inteira; o tooltip continua dando o número exato.
            "labels": [{"properties": {"show": _b(False)}}],
            "lineStyles": [{"properties": {"strokeWidth": _n(3)}}],
            "legend": [{"properties": {"show": _b(True), "position": _s("Top"), "fontSize": _n(8)}}],
            **_axis_fonts(),
        },
        container=_title("Fluxo x Vendas", "Fluxo somado dos registros; vendas/m² média"),
    )

    page.add(
        "p1Sazonalidade",
        660,
        508,
        548,
        200,
        "pivotTable",
        roles={
            "Columns": [_projection(_column("meses", "rotulo"), "meses", "rotulo", "Mês")],
            "Values": [
                _projection(
                    _measure("metricas", "Indice sazonal de vendas"),
                    "metricas",
                    "Indice sazonal de vendas",
                    "Vendas",
                ),
                _projection(
                    _measure("metricas", "Indice sazonal de fluxo"),
                    "metricas",
                    "Indice sazonal de fluxo",
                    "Fluxo",
                ),
                _projection(
                    _measure("metricas", "Evento no mes"), "metricas", "Evento no mes", "Evento"
                ),
            ],
        },
        sorts=[_sort(_column("meses", "rotulo"))],
        objects={
            # Sem "subTotals": desligá-los fez o Desktop transpor a matriz inteira (meses viraram
            # linhas com um Total). A coluna Total fica fora da vista, atrás de um scroll curto —
            # preço menor que uma matriz virada.
            # Fonte 7 nos valores: é o rótulo de evento ("Setembro", "Nam./Jun.") que dita a
            # largura das colunas, e com fonte 8 Nov/Dez saem da vista. O respiro vem do
            # rowPadding, que não alarga nada.
            "values": [{"properties": {"valuesOnRow": _b(True), "fontSize": _n(7)}}],
            "columnHeaders": [{"properties": {"fontSize": _n(7)}}],
            "rowHeaders": [{"properties": {"fontSize": _n(7)}}],
            "grid": [{"properties": {"rowPadding": _n(12)}}],
        },
        container=_title("Sazonalidade Observada", "Índice 100 = média anual no contexto"),
    )

    page.add(
        "p1Distribuicao",
        248,
        716,
        360,
        172,
        "donutChart",
        roles={
            "Category": [_projection(_column("lojas", "loja"), "lojas", "loja", "Loja")],
            "Y": [
                _projection(
                    _measure("metricas", "Vendas por m2 media"),
                    "metricas",
                    "Vendas por m2 media",
                    "Vendas/m²",
                )
            ],
        },
        sorts=[_sort(_measure("metricas", "Vendas por m2 media"), "Descending")],
        objects={
            "labels": [
                {
                    "properties": {
                        "show": _b(True),
                        "labelStyle": _s("Percent of total"),
                        "fontSize": _n(8),
                    }
                }
            ],
            "legend": [
                {"properties": {"show": _b(True), "position": _s("RightCenter"), "fontSize": _n(8)}}
            ],
        },
        container=_title("Distribuição de Vendas/m²"),
    )

    page.add(
        "p1Comparativo",
        620,
        716,
        588,
        172,
        "tableEx",
        roles={
            "Values": [
                _projection(_column("lojas", "loja"), "lojas", "loja", "Loja"),
                _projection(
                    _measure("metricas", "Vendas por m2 media"),
                    "metricas",
                    "Vendas por m2 media",
                    "Vendas/m²",
                ),
                _projection(
                    _measure("metricas", "Aluguel por m2 medio"),
                    "metricas",
                    "Aluguel por m2 medio",
                    "Aluguel/m²",
                ),
                _projection(
                    _measure("metricas", "Fluxo medio (mil)"),
                    "metricas",
                    "Fluxo medio (mil)",
                    "Fluxo médio (mil)",
                ),
                _projection(
                    _measure("metricas", "Vendas vs media do contexto pct"),
                    "metricas",
                    "Vendas vs media do contexto pct",
                    "Vendas vs média",
                ),
            ]
        },
        sorts=[_sort(_measure("metricas", "Vendas por m2 media"), "Descending")],
        objects=_table_objects(
            [
                ("lojas.loja", 132),
                ("metricas.Vendas por m2 media", 108),
                ("metricas.Aluguel por m2 medio", 108),
                ("metricas.Fluxo medio (mil)", 110),
                ("metricas.Vendas vs media do contexto pct", 104),
            ],
            row_padding=2,
        ),
        container=_title(
            "Comparativo Observado por Loja", "Valores calculados só das observações no contexto"
        ),
    )

    return page


def _estrutura_pca() -> _Page:
    page = _Page()
    _sidebar(
        page,
        "p2",
        [("Visão Executiva", "visaoExecutiva"), ("Modelo e Cenário", "modeloCenario")],
    )
    _header(
        page,
        "p2",
        "Estrutura Multivariada | PCA",
        "Covariância padronizada das observações com lag — descrição, não importância supervisionada",
    )
    cards = [
        ("p2CardKmo", "pca_diagnostico", "KMO global", "KMO global"),
        ("p2CardBartlett", "pca_diagnostico", "Bartlett p-valor", "Bartlett — p-valor"),
        ("p2CardPc1", "pca_variancia", "Variancia PC1 pct", "Variância em PC1 (%)"),
        ("p2CardObs", "pca_diagnostico", "Observacoes do PCA", "Observações (com lag)"),
    ]
    for index, (name, table, measure, label) in enumerate(cards):
        page.card(name, 248 + index * 336, 84, 318, 84, table, measure, title=label, size=18)

    page.add(
        "p2Variancia",
        248,
        184,
        660,
        380,
        "lineClusteredColumnComboChart",
        roles={
            "Category": [
                _projection(_column("pca_variancia", "componente"), "pca_variancia", "componente", "Componente")
            ],
            "Y": [
                _projection(
                    _measure("pca_variancia", "Variancia individual pct"),
                    "pca_variancia",
                    "Variancia individual pct",
                    "Individual (%)",
                )
            ],
            "Y2": [
                _projection(
                    _measure("pca_variancia", "Variancia acumulada pct"),
                    "pca_variancia",
                    "Variancia acumulada pct",
                    "Acumulada (%)",
                )
            ],
        },
        sorts=[_sort(_column("pca_variancia", "componente"))],
        objects={
            "labels": [{"properties": {"show": _b(True), "fontSize": _n(8)}}],
            "lineStyles": [{"properties": {"strokeWidth": _n(3)}}],
            "legend": [{"properties": {"show": _b(True), "position": _s("Top"), "fontSize": _n(8)}}],
            **_axis_fonts(),
        },
        container=_title("Variância explicada", "Individual e acumulada por componente"),
    )

    page.add(
        "p2Cargas",
        920,
        184,
        666,
        380,
        "tableEx",
        roles={
            "Values": [
                _projection(_column("pca_cargas", "rotulo"), "pca_cargas", "rotulo", "Variável"),
                _projection(_column("pca_cargas", "PC1"), "pca_cargas", "PC1"),
                _projection(_column("pca_cargas", "PC2"), "pca_cargas", "PC2"),
                _projection(_column("pca_cargas", "PC3"), "pca_cargas", "PC3"),
            ]
        },
        sorts=[_sort(_column("pca_cargas", "PC1"), "Descending")],
        objects=_table_objects(
            [
                ("pca_cargas.rotulo", 230),
                ("pca_cargas.PC1", 135),
                ("pca_cargas.PC2", 135),
                ("pca_cargas.PC3", 135),
            ]
        ),
        container=_title(
            "Cargas dos três primeiros componentes",
            "Cargas completas em artifacts/pca/loadings.csv",
        ),
    )

    for index, component in enumerate(["PC1", "PC2"]):
        page.add(
            f"p2Barras{component}",
            248 + index * 452,
            572,
            440,
            316,
            "clusteredBarChart",
            roles={
                "Category": [
                    _projection(_column("pca_cargas", "rotulo"), "pca_cargas", "rotulo", "Variável")
                ],
                "Y": [
                    _projection(
                        _measure("pca_cargas", f"Carga em {component}"),
                        "pca_cargas",
                        f"Carga em {component}",
                        f"Carga em {component}",
                    )
                ],
                "Tooltips": [
                    _projection(
                        _measure("pca_cargas", f"Carga em {component} (abs)"),
                        "pca_cargas",
                        f"Carga em {component} (abs)",
                        "|carga|",
                    )
                ],
            },
            sorts=[_sort(_measure("pca_cargas", f"Carga em {component} (abs)"), "Descending")],
            objects={
                "dataPoint": [{"properties": {"fill": _solid(NAVY if index == 0 else "#17648A")}}],
                "labels": [{"properties": {"show": _b(True), "fontSize": _n(8)}}],
                "legend": [{"properties": {"show": _b(False)}}],
                "categoryAxis": [{"properties": {"fontSize": _n(8), "maxMarginFactor": _n(45)}}],
                "valueAxis": [{"properties": {"fontSize": _n(8)}}],
            },
            container=_title(
                f"Cargas em {component}",
                "Aluguel reajustado e sazonalidade dominam"
                if index == 0
                else "Nível de aluguel e vendas defasadas",
            ),
        )
    page.textbox(
        "p2ComoLer",
        1152,
        572,
        434,
        316,
        [
            _paragraph(_run("Como ler este PCA", size=11, bold=True, color=INK)),
            _paragraph(
                _run(
                    "PC1 amarra aluguel reajustado, vendas do mês anterior e a sazonalidade de "
                    "verão no mesmo eixo: é o retrato da temporada aquecida, não um ranking do "
                    "que importa para prever vendas.",
                    size=9,
                    color=SLATE,
                )
            ),
            _paragraph(
                _run(
                    "PC2 separa o nível de aluguel e as vendas defasadas dos períodos "
                    "promocionais: loja cara e loja em promoção puxam para lados opostos.",
                    size=9,
                    color=SLATE,
                )
            ),
            _paragraph(
                _run(
                    "KMO e Bartlett ficam como descrição, sem teste formal: os doze meses de "
                    "uma mesma loja não são observações independentes. A estabilidade das "
                    "cargas foi conferida por bootstrap, reamostrando lojas inteiras.",
                    size=9,
                    color=SLATE,
                )
            ),
        ],
    )
    return page


def _modelo_cenario() -> _Page:
    page = _Page()
    _sidebar(
        page,
        "p3",
        [("Visão Executiva", "visaoExecutiva"), ("Estrutura · PCA", "estruturaPca")],
    )
    _header(
        page,
        "p3",
        "Modelo Publicado | Cenário de Fluxo",
        "Rolling origin de abril a setembro · outubro–dezembro reservados à avaliação final",
    )
    cards = [
        ("p3CardCampeao", "modelos", "Campeao", "Modelo campeão", 16),
        ("p3CardHoldout", "holdout", "MAE do holdout", "MAE holdout (out–dez)", 18),
        ("p3CardMae", "modelos", "MAE do campeao", "MAE de seleção", 18),
        ("p3CardIntervalo", "modelos", "Intervalo do MAE", "Incerteza (IC exploratório)", 11),
        ("p3CardResiduo", "validacao", "Residuo absoluto medio (campeao)", "Resíduo absoluto médio", 18),
    ]
    for index, (name, table, measure, label, size) in enumerate(cards):
        page.card(name, 248 + index * 268, 84, 254, 84, table, measure, title=label, size=size, wrap=True)

    page.add(
        "p3Leaderboard",
        248,
        184,
        780,
        250,
        "tableEx",
        roles={
            "Values": [
                _projection(_column("modelos", "modelo"), "modelos", "modelo", "Modelo"),
                _projection(_column("modelos", "mae"), "modelos", "mae", "MAE"),
                _projection(_column("modelos", "mae_ci_low"), "modelos", "mae_ci_low", "MAE IC baixo"),
                _projection(_column("modelos", "mae_ci_high"), "modelos", "mae_ci_high", "MAE IC alto"),
                _projection(_column("modelos", "rmse"), "modelos", "rmse", "RMSE"),
                _projection(
                    _column("modelos", "unseen_history_rmse"),
                    "modelos",
                    "unseen_history_rmse",
                    "Loja inédita (RMSE)",
                ),
                _projection(
                    _column("modelos", "cold_start_rmse"),
                    "modelos",
                    "cold_start_rmse",
                    "Cold start (RMSE)",
                ),
            ]
        },
        sorts=[_sort(_column("modelos", "mae"))],
        objects=_table_objects(
            [
                ("modelos.modelo", 120),
                ("modelos.mae", 88),
                ("modelos.mae_ci_low", 95),
                ("modelos.mae_ci_high", 95),
                ("modelos.rmse", 88),
                ("modelos.unseen_history_rmse", 127),
                ("modelos.cold_start_rmse", 127),
            ]
        ),
        container=_title(
            "Leaderboard de validação", "IC exploratório por bootstrap; loja inédita em dois cenários"
        ),
    )

    page.add(
        "p3Validacao",
        1040,
        184,
        546,
        250,
        "lineChart",
        roles={
            "Category": [_projection(_column("meses", "rotulo"), "meses", "rotulo", "Mês")],
            "Y": [
                _projection(
                    _measure("validacao", "Observado (campeao)"),
                    "validacao",
                    "Observado (campeao)",
                    "Observado",
                ),
                _projection(
                    _measure("validacao", "Previsto (campeao)"),
                    "validacao",
                    "Previsto (campeao)",
                    "Previsto",
                ),
            ],
        },
        sorts=[_sort(_column("meses", "rotulo"))],
        objects={
            "dataPoint": [
                {
                    "selector": {"metadata": "validacao.Observado (campeao)"},
                    "properties": {"fill": _solid(BLUE)},
                },
                {
                    "selector": {"metadata": "validacao.Previsto (campeao)"},
                    "properties": {"fill": _solid(TEAL)},
                },
            ],
            "legend": [{"properties": {"show": _b(True), "position": _s("Top"), "fontSize": _n(8)}}],
            **_axis_fonts(),
        },
        container=_title("Validação rolling origin", "Médias mensais out-of-fold do campeão"),
    )

    page.slicer(
        "p3SimLoja", 248, 446, 250, 64, "lojas", "loja", title="Loja", on_sidebar=False
    )
    page.slicer(
        "p3SimMes", 248, 518, 250, 64, "meses", "rotulo", title="Mês", on_sidebar=False
    )
    page.slicer(
        "p3SimVariacao",
        248,
        590,
        250,
        64,
        "cenario",
        "variacao_pct",
        title="Variação do fluxo (%)",
        on_sidebar=False,
        default_value=10,
    )
    page.card(
        "p3SimDif",
        516,
        446,
        300,
        120,
        "cenario",
        "Cenario diferenca pct texto",
        title="Diferença prevista",
        size=20,
        color=TEAL,
    )
    page.card(
        "p3SimAbs",
        516,
        574,
        300,
        80,
        "cenario",
        "Cenario diferenca abs texto",
        title="Diferença em R$/m²",
        size=16,
    )
    page.card(
        "p3SimResumo",
        824,
        446,
        340,
        120,
        "cenario",
        "Cenario resumo",
        title="Base → cenário",
        size=10,
        color=SLATE,
        wrap=True,
    )
    page.textbox(
        "p3SimNota",
        824,
        574,
        340,
        36,
        [
            _paragraph(
                _run("Cenário associativo — não é efeito causal garantido.", size=9, color=SLATE)
            )
        ],
    )
    page.textbox(
        "p3Limitacoes",
        1180,
        446,
        406,
        208,
        [
            _paragraph(_run("Limitações", size=11, bold=True, color=INK)),
            _paragraph(
                _run(
                    "A base cobre um único ciclo anual, então previsão de longo horizonte não se "
                    "sustenta — e como cada mês tem exatamente um evento, não dá para separar o "
                    "efeito do evento do efeito do próprio mês.",
                    size=9,
                    color=SLATE,
                )
            ),
            _paragraph(
                _run(
                    "A faixa de incerteza vem dos resíduos da própria validação, sem calibração "
                    "independente. E a diferença entre cenários é o que o modelo associa a mais "
                    "fluxo, não o que uma campanha causaria de fato.",
                    size=9,
                    color=SLATE,
                )
            ),
        ],
    )

    page.add(
        "p3ErroPorLoja",
        248,
        662,
        780,
        226,
        "tableEx",
        roles={
            "Values": [
                _projection(_column("lojas", "loja"), "lojas", "loja", "Loja"),
                _projection(
                    _measure("validacao", "Observado (campeao)"),
                    "validacao",
                    "Observado (campeao)",
                    "Observado",
                ),
                _projection(
                    _measure("validacao", "Previsto (campeao)"),
                    "validacao",
                    "Previsto (campeao)",
                    "Previsto",
                ),
                _projection(
                    _measure("validacao", "Residuo absoluto medio (campeao)"),
                    "validacao",
                    "Residuo absoluto medio (campeao)",
                    "Resíduo absoluto médio",
                ),
            ]
        },
        sorts=[_sort(_measure("validacao", "Residuo absoluto medio (campeao)"), "Descending")],
        objects=_table_objects(
            [
                ("lojas.loja", 200),
                ("validacao.Observado (campeao)", 175),
                ("validacao.Previsto (campeao)", 175),
                ("validacao.Residuo absoluto medio (campeao)", 190),
            ]
        ),
        container=_title("Erro por loja no campeão", "Médias das previsões out-of-fold"),
    )
    page.textbox(
        "p3Notas",
        1040,
        662,
        546,
        226,
        [
            _paragraph(_run("De onde vêm estes números", size=11, bold=True, color=INK)),
            _paragraph(
                _run(
                    "O Power BI não roda modelo nenhum na atualização. Cada combinação de loja, "
                    "mês e variação de fluxo foi calculada antes, pelo mesmo serviço que atende "
                    "a API e o dashboard web, e gravada como dado de apoio do projeto.",
                    size=9,
                    color=SLATE,
                )
            ),
            _paragraph(
                _run(
                    "Por construção, o número exibido aqui é o que a aplicação web mostraria "
                    "para o mesmo cenário.",
                    size=9,
                    color=SLATE,
                )
            ),
        ],
    )
    return page


PAGE_ORDER = ["visaoExecutiva", "estruturaPca", "modeloCenario"]


def report_files() -> dict[str, dict[str, Any]]:
    """Every JSON file of the report definition, keyed by path relative to ``definition/``."""
    pages = {
        "visaoExecutiva": ("1 · Visão executiva", _visao_executiva()),
        "estruturaPca": ("2 · Estrutura (PCA)", _estrutura_pca()),
        "modeloCenario": ("3 · Modelo e cenário", _modelo_cenario()),
    }
    files: dict[str, dict[str, Any]] = {
        "report.json": {
            "$schema": REPORT_SCHEMA,
            "themeCollection": {
                "baseTheme": {
                    "name": "CY24SU10",
                    "reportVersionAtImport": "5.61",
                    "type": "SharedResources",
                },
                "customTheme": {
                    "name": THEME_NAME,
                    "reportVersionAtImport": "5.61",
                    "type": "RegisteredResources",
                },
            },
            "layoutOptimization": "None",
            "resourcePackages": [
                {
                    "name": "RegisteredResources",
                    "type": "RegisteredResources",
                    "items": [
                        {"name": THEME_NAME, "path": THEME_NAME, "type": "CustomTheme"}
                    ],
                }
            ],
            "annotations": [{"name": "defaultPage", "value": "visaoExecutiva"}],
        },
        "version.json": {"$schema": VERSION_SCHEMA, "version": "2.0.0"},
        "pages/pages.json": {
            "$schema": PAGES_SCHEMA,
            "pageOrder": PAGE_ORDER,
            "activePageName": "visaoExecutiva",
        },
    }
    for name in PAGE_ORDER:
        display_name, page = pages[name]
        files[f"pages/{name}/page.json"] = _page_definition(name, display_name)
        for visual_name, visual in page.visuals.items():
            files[f"pages/{name}/visuals/{visual_name}/visual.json"] = visual
    return files


def static_resources() -> dict[str, dict[str, Any]]:
    """Files under ``StaticResources/RegisteredResources/``, keyed by file name."""
    return {
        THEME_NAME: {
            "name": "ShoppingIntelligence",
            "dataColors": DATA_COLORS,
            "foreground": INK,
            "background": "#FFFFFF",
            "tableAccent": NAVY,
        }
    }
