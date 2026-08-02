"""Generate the PBIR report definition of the PBIP project.

    python -m src.reporting.pbip_report

The semantic model (`MallRevenue.SemanticModel/`) is hand-written TMDL and stays that way — it is
meant to be read and diffed. The report is ~20 small JSON files that must agree with each other on
page names, visual names and field references, so it is emitted from one place instead: a renamed
measure then breaks the build here rather than silently blanking a visual in Power BI.

Every schema URL and required property below came from the Microsoft JSON schemas, not from memory:
  https://github.com/microsoft/json-schemas/tree/main/fabric/item/report/definition

No data values live in these files. They reference measures and columns by name; the numbers arrive
when Power BI Desktop refreshes the model against data/processed/.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .sources import REPO_ROOT

import sys

RAIZ = REPO_ROOT / "powerbi" / "MallRevenue.Report"
DEF = RAIZ / "definition"

S = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
S_PAGE = f"{S}/page/1.0.0/schema.json"
S_VISUAL = f"{S}/visualContainer/1.0.0/schema.json"
S_PAGES = f"{S}/pagesMetadata/1.0.0/schema.json"
S_REPORT = f"{S}/report/1.0.0/schema.json"
S_VERSION = f"{S}/versionMetadata/1.0.0/schema.json"

LARGURA, ALTURA = 1280, 720

# A faixa de filtros ocupa a esquerda de TODAS as páginas, sempre nas mesmas coordenadas: quem
# aprende onde fica o filtro de loja na página 1 não vai procurá-lo de novo na 2. O conteúdo
# começa depois dela e vai até 8px da borda direita.
FAIXA_X, FAIXA_W = 8, 190
COL_X = FAIXA_X + FAIXA_W + 8          # 206
COL_W = LARGURA - COL_X - 8            # 1066


def _texto(valor: str) -> dict:
    """Um literal de texto como o Power BI o escreve: aspas simples, e aspa dobrada escapa."""
    return {"expr": {"Literal": {"Value": "'" + valor.replace("'", "''") + "'"}}}


def _logico(valor: bool) -> dict:
    return {"expr": {"Literal": {"Value": "true" if valor else "false"}}}


def _numero(valor: float) -> dict:
    """`D` é o sufixo de Double na gramática de literais da `semanticQuery`."""
    return {"expr": {"Literal": {"Value": f"{valor:g}D"}}}


def campo(tipo: str, entidade: str, propriedade: str,
          rotulo: str | None = None, formato: str | None = None) -> dict:
    """A field reference. `tipo` is Measure or Column; the shape is the same for both.

    `rotulo` vira `displayName`: renomeia o campo dentro daquele visual. É o que faz a segmentação
    escrever "Mês" em vez de "mes_nome" sem depender de nenhuma propriedade de formatação
    adivinhada — `displayName` está no schema de `RoleProjection`.
    `formato` troca o formato só ali, que é como a matriz de 12 colunas cabe em 640px.
    """
    p: dict = {
        "field": {
            tipo: {
                "Expression": {"SourceRef": {"Entity": entidade}},
                "Property": propriedade,
            }
        },
        "queryRef": f"{entidade}.{propriedade}",
        "nativeQueryRef": propriedade,
    }
    if rotulo is not None:
        p["displayName"] = rotulo
    if formato is not None:
        p["format"] = formato
    return p


#: Nomes das funções de agregação, na numeração do schema `semanticQuery` (QueryAggregateFunction).
AGREGACOES = {"Sum": 0, "Avg": 1, "DistinctCount": 2, "Min": 3, "Max": 4}


def campo_agregado(entidade: str, propriedade: str, funcao: str = "Avg",
                   rotulo: str | None = None) -> dict:
    """Uma coluna agregada.

    O gráfico de dispersão exige isto: com uma coluna em Detalhes (aqui, `loja`), o Power BI recusa
    eixos X/Y que sejam colunas cruas — «Remova os Valores para exibir os pares de eixos x e y» — e
    desenha a moldura do visual com um X no meio em vez do gráfico. Como dim_loja tem uma linha por
    loja, a média sobre o grupo `loja` devolve o próprio valor: a agregação satisfaz o motor sem
    mudar número nenhum.

    `rotulo` importa mais aqui do que numa coluna crua: sem ele o eixo sai escrito
    "Média de aluguel_m2_medio", que é o nome interno somado ao nome da agregação.
    """
    p: dict = {
        "field": {
            "Aggregation": {
                "Expression": {"Column": {"Expression": {"SourceRef": {"Entity": entidade}},
                                          "Property": propriedade}},
                "Function": AGREGACOES[funcao],
            }
        },
        "queryRef": f"{funcao}({entidade}.{propriedade})",
        "nativeQueryRef": propriedade,
    }
    if rotulo is not None:
        p["displayName"] = rotulo
    return p


# Largura média de caractere, em px de página, medida no Desktop: o subtítulo de um visual de
# 560px cortou em 99 caracteres a 9pt, e um título a 11pt negrito cabe com 6.6px por caractere.
# O Power BI corta o texto com reticências sem avisar — um título cortado no meio de uma ressalva
# é pior que nenhum, porque some justamente a parte que ressalva.
LARGURA_CARACTERE = {"title": 6.6, "subTitle": 5.5}
MARGEM_TEXTO = 20                      # o preenchimento interno do cabeçalho do visual


def _conferir_texto(nome: str, w: int, container: dict) -> None:
    for chave, por_caractere in LARGURA_CARACTERE.items():
        for bloco in container.get(chave, []):
            texto = bloco["properties"]["text"]["expr"]["Literal"]["Value"].strip("'")
            cabem = int((w - MARGEM_TEXTO) / por_caractere)
            if len(texto) > cabem:
                raise ValueError(
                    f"{nome}: {chave} com {len(texto)} caracteres num visual de {w}px — o Power BI "
                    f"corta em ~{cabem} e escreve reticências. Encurte:\n    {texto}")


def visual(nome: str, x: int, y: int, w: int, h: int, tipo: str,
           projecoes: dict | None = None, container: dict | None = None,
           objetos: dict | None = None, ordem: list[tuple[dict, str]] | None = None) -> dict:
    if container:
        _conferir_texto(nome, w, container)
    v: dict = {"visualType": tipo}
    if projecoes:
        q: dict = {}
        if ordem:
            q["sortDefinition"] = {
                "sort": [{"field": c["field"], "direction": d} for c, d in ordem],
                "isDefaultSort": True,
            }
        q["queryState"] = {papel: {"projections": campos}
                           for papel, campos in projecoes.items()}
        v["query"] = q
    if objetos:
        v["objects"] = objetos
    if container:
        v["visualContainerObjects"] = container
    return {
        "$schema": S_VISUAL,
        "name": nome,
        "position": {"x": x, "y": y, "width": w, "height": h, "z": 0},
        "visual": v,
    }


def titulo(texto: str, sub: str | None = None) -> dict:
    """Título do visual — e, quando há o que ressalvar, uma linha de subtítulo.

    Fica em `visualContainerObjects`, que é onde o schema do PBIR v2 tipa `title` e `subTitle`
    (`objects` é o lugar antigo, do layout do .pbix). O subtítulo é o que substitui os parágrafos
    de rodapé: a ressalva viaja colada ao visual que ela ressalva, uma linha, em vez de virar
    parede de texto no fim da página.
    """
    obj: dict = {"title": [{"properties": {
        "show": _logico(True),
        "text": _texto(texto),
        "fontSize": _numero(11),
        "bold": _logico(True),
    }}]}
    if sub is not None:
        obj["subTitle"] = [{"properties": {
            "show": _logico(True),
            "text": _texto(sub),
            "fontSize": _numero(9),
        }}]
    return obj


def texto_livre(nome: str, x: int, y: int, w: int, h: int, paragrafos: list[list[tuple[str, int, bool]]]) -> dict:
    """A textbox. Each paragraph is a list of (text, pt size, bold) runs."""
    return visual(nome, x, y, w, h, "textbox", objetos={
        "general": [{"properties": {"paragraphs": [
            {"textRuns": [
                {"value": t,
                 "textStyle": {"fontSize": f"{pt}pt", **({"fontWeight": "bold"} if b else {})}}
                for t, pt, b in runs
            ]}
            for runs in paragrafos
        ]}}]
    })


def cabecalho(nome: str, chamada: str, complemento: str) -> dict:
    """O título da página: UMA linha, manchete em negrito e o resto em corpo pequeno."""
    return texto_livre(nome, COL_X, 8, COL_W, 40,
                       [[(chamada + "   ", 17, True), (complemento, 10, False)]])


def cartao(nome: str, x: int, y: int, w: int, h: int, entidade: str, medida: str,
           rotulo: str, pt: int = 20, quebrar: bool = False) -> dict:
    """Um KPI.

    O corpo é fixado em `pt` de propósito. Com a fonte automática o cartão dimensiona o texto pela
    ALTURA e depois corta o que não couber na largura — era daí que vinham "R$ 1,67 …" e
    "Dezemb…", que é um KPI que esconde o número que ele existe para mostrar. Em 20pt o maior valor
    do painel ("R$ 1.804,73", 11 caracteres) ocupa cerca de 130px num cartão de 205px.

    O rótulo de categoria fica escondido porque o título do contêiner já diz o que é, com um nome
    escrito para gente em vez do nome interno da medida.
    """
    objetos: dict = {
        # `labelDisplayUnits` 1 é «nenhuma»: sem isto o cartão escolhe a unidade sozinho e o KPI de
        # vendas sai "R$ 1,67 Mil", que esconde as centenas do número que ele existe para mostrar.
        "labels": [{"properties": {"fontSize": _numero(pt), "labelDisplayUnits": _numero(1)}}],
        "categoryLabels": [{"properties": {"show": _logico(False)}}],
    }
    if quebrar:
        objetos["wordWrap"] = [{"properties": {"show": _logico(True)}}]
    return visual(nome, x, y, w, h, "card",
                  {"Values": [campo("Measure", entidade, medida)]},
                  container=titulo(rotulo), objetos=objetos)


def eixo_compacto(pt: int = 8) -> dict:
    """Reduz a fonte do eixo de categorias.

    Não é estética: num gráfico de barras a altura mínima de cada barra acompanha a altura do
    rótulo, e com o corpo padrão só sete das dez lojas cabiam — as outras três iam para trás de uma
    barra de rolagem, que é onde ninguém as vê. A 8pt as dez entram no mesmo espaço.
    """
    return {"categoryAxis": [{"properties": {"fontSize": _numero(pt)}}]}


def celulas_compactas(pt: int = 7) -> dict:
    """O mesmo problema na matriz e nas tabelas, no outro eixo: com o corpo padrão só dez das doze
    colunas de mês cabiam, e novembro e dezembro — o pico do ano — ficavam atrás da rolagem
    horizontal. Na tabela da página 3 era igual, na vertical: agosto a dezembro fora da vista."""
    return {alvo: [{"properties": {"fontSize": _numero(pt)}}]
            for alvo in ("values", "columnHeaders", "rowHeaders")}


def faixa_de_filtros(p: str) -> list[dict]:
    """As três segmentações, idênticas e nas MESMAS coordenadas nas três páginas.

    Sem segmentação não existe filtro cruzado, e sem filtro cruzado o Power BI não está sendo usado
    como Power BI — era o buraco que o dono do projeto viu de primeira ("kd os filtros?").

    As três resolvem pelos dois relacionamentos que o modelo tem, sem precisar de nenhum novo:
    `dim_loja[loja]` e `serie_mensal[mes_num]` filtram `fato_loja_mes`, então escolher uma loja ou
    um mês repinta todo visual construído sobre o fato. O que elas NÃO alcançam é `correlacoes`,
    `cenario_marco` e `projecao`, deliberadamente soltas — cada uma alimenta um visual só, e é
    assim que se quer.

    A ordenação dos meses não é feita aqui: `mes_nome` e `evento` já têm `sortByColumn: mes_num` no
    TMDL (docs/POWERBI-IMPORT.md §4), então a lista sai em ordem de calendário em vez de
    alfabética — que é o que traria Abril antes de Janeiro e mataria a leitura sazonal.
    """
    return [
        texto_livre(f"{p}FaixaTitulo", FAIXA_X, 8, FAIXA_W, 26, [[("FILTROS", 11, True)]]),
        visual(f"{p}SlicerLoja", FAIXA_X, 38, FAIXA_W, 232, "slicer",
               {"Values": [campo("Column", "dim_loja", "loja", rotulo="Loja")]}),
        visual(f"{p}SlicerMes", FAIXA_X, 276, FAIXA_W, 212, "slicer",
               {"Values": [campo("Column", "serie_mensal", "mes_nome", rotulo="Mês")]}),
        visual(f"{p}SlicerEvento", FAIXA_X, 494, FAIXA_W, 212, "slicer",
               {"Values": [campo("Column", "serie_mensal", "evento", rotulo="Evento")]}),
    ]


# --------------------------------------------------------------------- páginas

def pagina_de(nome: str, rotulo: str) -> dict:
    return {
        "$schema": S_PAGE, "name": nome, "displayName": rotulo,
        "displayOption": "FitToPage", "width": LARGURA, "height": ALTURA,
    }


def pagina_1() -> tuple[dict, list[dict]]:
    """Visão executiva: cinco KPIs e quatro visuais em grade, todos sobre o fato ou a série.

    Menos a matriz, tudo aqui é filtrável pelas três segmentações da faixa — é a página onde o
    filtro cruzado se demonstra sozinho: escolher uma loja repinta os cinco cartões, o ranking, a
    matriz e a curva de vendas por visitante.
    """
    vendas_loja = campo("Measure", "fato_loja_mes", "Vendas por m2 media", rotulo="Vendas R$/m²")
    visuais = [
        cabecalho("p1Titulo", "Como o ano se comporta",
                  "e onde está o buraco — Março é o vale, Dezembro o pico, e a distância entre "
                  "lojas é maior que a distância entre meses"),

        cartao("p1CardVendas", COL_X, 52, 205, 88,
               "fato_loja_mes", "Vendas por m2 media", "Vendas R$/m² (média)"),
        # NÃO voltar para `Fluxo mil`, que é `SUM(fato_loja_mes[fluxo_mil])`. Somar as 10
        # lojas conta a mesma pessoa várias vezes, `_SEM_SOMA["fluxo_mil"]` declara isso
        # proibido, e `policy.py` RECUSA a pergunta — este cartão publicava o número
        # recusado, com o título "Visitantes do ano (mil)". `tests/test_pbip_semantica.py`
        # reprova se ele voltar.
        cartao("p1CardFluxo", COL_X + 215, 52, 205, 88,
               "fato_loja_mes", "Fluxo por loja medio", "Fluxo por loja (mil, média)"),
        cartao("p1CardAluguel", COL_X + 430, 52, 205, 88,
               "dim_loja", "Aluguel pct das vendas", "Aluguel % das vendas"),
        cartao("p1CardPior", COL_X + 645, 52, 205, 88,
               "serie_mensal", "Pior mes", "Pior mês"),
        cartao("p1CardMelhor", COL_X + 860, 52, 205, 88,
               "serie_mensal", "Melhor mes", "Melhor mês"),

        visual("p1Linha", COL_X, 148, 640, 250, "lineChart", {
            "Category": [campo("Column", "serie_mensal", "mes_nome", rotulo="Mês")],
            "Y": [campo("Measure", "serie_mensal", "Indice de vendas", rotulo="Índice de vendas"),
                  campo("Measure", "serie_mensal", "Indice de fluxo", rotulo="Índice de fluxo")],
        }, titulo("Índice mensal de vendas e de fluxo",
                  "1,0 é a média do ano. Março é o vale — e é o único mês sem evento.")),

        # 340px de altura, e não 250, por uma razão medida: o Power BI reserva cerca de 24px por
        # barra e põe rolagem no que não couber. Em 250px só sete das dez lojas apareciam — e um
        # ranking que esconde o rodapé da lista é justamente o ranking que não serve.
        visual("p1Ranking", COL_X + 650, 148, 416, 340, "barChart", {
            "Category": [campo("Column", "dim_loja", "loja", rotulo="Loja")],
            "Y": [vendas_loja],
        }, titulo("Ranking de lojas por vendas R$/m²",
                  "A dispersão que a média esconde."),
               objetos=eixo_compacto(), ordem=[(vendas_loja, "Descending")]),

        visual("p1Vpv", COL_X + 650, 496, 416, 168, "columnChart", {
            "Category": [campo("Column", "serie_mensal", "mes_nome", rotulo="Mês")],
            "Y": [campo("Measure", "serie_mensal", "Vendas por visitante indice",
                        rotulo="Vendas por visitante (índice)")],
        }, titulo("Vendas por visitante: cai no fim do ano")),

        # `format` aqui é o que faz 12 colunas caberem: sem ele cada célula sai "R$ 1.804,73" e a
        # matriz corta os últimos meses do ano — justo novembro e dezembro, que são o pico.
        visual("p1Matriz", COL_X, 406, 640, 258, "pivotTable", {
            "Rows": [campo("Column", "dim_loja", "loja", rotulo="Loja")],
            "Columns": [campo("Column", "fato_loja_mes", "mes_nome", rotulo="Mês")],
            "Values": [campo("Measure", "fato_loja_mes", "Vendas por m2 media",
                             rotulo="R$/m²", formato="#,##0")],
        }, titulo("Loja × mês, vendas R$/m²",
                  "O detalhe por trás dos agregados: as 120 linhas da base."),
               objetos=celulas_compactas()),

        # O que sobrou dos três parágrafos: duas linhas, e nenhuma das duas ressalvas se perdeu.
        texto_livre("p1Notas", COL_X, 664, COL_W, 48, [
            [("Tudo em R$ por m²: a base não traz a área de cada loja, então não existe "
              "receita em R$ absoluto. A GLA por loja é o primeiro item da lista de dados "
              "que pediríamos.", 9, False)],
            [("Evento e mês são a mesma variável — 12 eventos para 12 meses. Um visual por evento "
              "descreve o mês, não o efeito do evento.", 9, False)],
        ]),
    ]
    return pagina_de("visaoExecutiva", "1 · Visão executiva"), faixa_de_filtros("p1") + visuais


def pagina_2() -> tuple[dict, list[dict]]:
    """A página do argumento: por que «aluguel alto = vendas altas» é leitura de agregado.

    A dispersão e o par de correlações vêm de `dim_loja` e de `correlacoes`, que descrevem a loja
    inteira no ano — filtrar por mês ali não faria sentido, e não faz: `correlacoes` é uma das
    tabelas soltas. Já o ranking de aluguel % e a tabela de detalhe respondem à faixa.
    """
    pct = campo("Measure", "dim_loja", "Aluguel pct das vendas", rotulo="Aluguel % das vendas")
    visuais = [
        cabecalho("p2Titulo", "«Aluguel alto = vendas altas»",
                  "é a leitura errada: a correlação é entre lojas, não dentro delas"),

        # Nenhum nome de loja mora aqui. O título descreve a FORMA do gráfico — «o ponto no alto
        # com a menor bolha» —, e quem é essa loja o próprio Power BI escreve, lendo do dado. Um
        # nome no código seria uma constante do universo: certo na base do empregador e errado no
        # substituto sintético, onde a permutação perfil→nome é sorteada da seed. E como este
        # gerador tem de reemitir byte a byte o que está commitado, um título que dependesse da
        # base montada faria o JSON commitado variar com quem roda.
        visual("p2Dispersao", COL_X, 52, 620, 280, "scatterChart", {
            "Category": [campo("Column", "dim_loja", "loja", rotulo="Loja")],
            "X": [campo_agregado("dim_loja", "aluguel_m2_medio", rotulo="Aluguel R$/m²")],
            "Y": [campo_agregado("dim_loja", "vendas_m2_media", rotulo="Vendas R$/m²")],
            "Size": [campo_agregado("dim_loja", "fluxo_mil_medio", rotulo="Fluxo (mil)")],
        }, titulo("Dez lojas: aluguel R$/m² contra vendas R$/m², bolha = fluxo",
                  "Cada bolha é uma loja; o tamanho é o fluxo. A reta que sobe é o que engana.")),

        visual("p2Correlacoes", COL_X + 630, 52, 436, 280, "clusteredColumnChart", {
            "Category": [campo("Column", "correlacoes", "par", rotulo="Par")],
            "Series": [campo("Column", "correlacoes", "estimador", rotulo="Estimador")],
            "Y": [campo("Measure", "correlacoes", "Correlacao r", rotulo="r")],
        }, titulo("A mesma correlação, dois estimadores",
                  "Agregado contra dentro da loja: trocam de lugar.")),

        # Sem subtítulo, e não por descuido: cada linha de cabeçalho come altura do gráfico, e são
        # dez lojas contra um mínimo de ~24px por barra. O fato que ia no subtítulo subiu para o
        # título, que ocupa a linha que já existia.
        visual("p2Pct", COL_X, 340, 520, 320, "barChart", {
            "Category": [campo("Column", "dim_loja", "loja", rotulo="Loja")],
            "Y": [pct],
        }, titulo("Aluguel % das vendas: percentual de contrato, não alavanca"),
               objetos=eixo_compacto(), ordem=[(pct, "Descending")]),

        visual("p2Tabela", COL_X + 530, 340, 536, 320, "tableEx", {
            "Values": [campo("Column", "dim_loja", "loja", rotulo="Loja"),
                       campo("Measure", "fato_loja_mes", "Vendas por m2 media", rotulo="Vendas R$/m²"),
                       campo("Measure", "fato_loja_mes", "Aluguel por m2 medio", rotulo="Aluguel R$/m²"),
                       campo("Measure", "dim_loja", "Aluguel pct das vendas", rotulo="Aluguel %")],
        }, titulo("Detalhe por loja")),

        texto_livre("p2Notas", COL_X, 668, COL_W, 44, [
            [("O aluguel não é alavanca: é atributo de loja — varia cerca de dez vezes mais entre "
              "lojas do que dentro da mesma loja ao longo do ano.", 9, False)],
            [("E o que resta é calendário: um degrau contratual único em julho, no semestre mais "
              "forte. Removendo a média por loja E por semestre, a correlação dentro da loja "
              "praticamente desaparece.", 9, False)],
        ]),
    ]
    return pagina_de("entreDentro", "2 · O que o agrupado esconde"), faixa_de_filtros("p2") + visuais


def pagina_3() -> tuple[dict, list[dict]]:
    """Projeção e cenário.

    Os três visuais da esquerda vêm de `projecao` e `cenario_marco`, que são tabelas soltas de
    propósito — a faixa de filtros não as alcança, e não deve: ligá-las por `mes_num` faria a
    projeção encolher junto com o mês escolhido noutro visual. O gráfico por evento, esse sim, é
    construído sobre o fato e reage à faixa; é o que mantém a segmentação viva nesta página.
    """
    vendas_mes = campo("Measure", "fato_loja_mes", "Vendas por m2 media", rotulo="Vendas R$/m²")
    visuais = [
        cabecalho("p3Titulo", "Projeção e cenário",
                  "extrapolação estruturada, não previsão validada: um único ciclo de 12 meses, "
                  "sem ano de holdout"),

        cartao("p3CardErro", COL_X, 52, 348, 88,
               "projecao", "Erro do ajuste pct", "Erro do ajuste (%) — dentro da amostra"),
        cartao("p3CardGanho", COL_X + 358, 52, 348, 88,
               "cenario_marco", "Ganho de vendas pct", "Ganho de vendas (%) no cenário"),
        cartao("p3CardReais", COL_X + 716, 52, 348, 88,
               "cenario_marco", "Ganho RS por m2", "Ganho R$/m² no mês"),

        visual("p3Projecao", COL_X, 148, 560, 250, "lineChart", {
            "Category": [campo("Column", "projecao", "mes_nome", rotulo="Mês")],
            "Y": [campo("Measure", "projecao", "Vendas observado", rotulo="Observado"),
                  campo("Measure", "projecao", "Vendas projetado", rotulo="Modelo")],
        }, titulo("Observado contra o modelo sazonal",
                  "Ajuste DENTRO da amostra, não acurácia de previsão.")),

        visual("p3Cenario", COL_X + 570, 148, 310, 250, "columnChart", {
            "Category": [campo("Column", "cenario_marco", "lift_fluxo_pct", rotulo="Lift de fluxo (%)")],
            "Y": [campo("Measure", "cenario_marco", "Ganho RS por m2", rotulo="Ganho R$/m²")],
        }, titulo("Campanha em março",
                  "Elasticidade de fluxo sazonal.")),

        visual("p3Slicer", COL_X + 890, 148, 176, 250, "slicer", {
            "Values": [campo("Column", "cenario_marco", "lift_fluxo_pct",
                             rotulo="Aumento de fluxo (%)")],
        }),

        # Por mês, e não por evento: 12 rótulos de evento não cabem em pé num visual desta altura —
        # o Power BI põe barra de rolagem e some com metade do ano. Como evento e mês são a mesma
        # variável, o eixo por mês diz o mesmo com rótulos que cabem, e a segmentação de evento
        # continua filtrando este gráfico pelo relacionamento serie_mensal → fato_loja_mes.
        visual("p3Evento", COL_X, 406, 520, 250, "columnChart", {
            "Category": [campo("Column", "fato_loja_mes", "mes_nome", rotulo="Mês")],
            "Y": [vendas_mes],
        }, titulo("Vendas R$/m² por mês",
                  "O evento É o mês: 12 eventos para 12 meses, um por mês.")),

        visual("p3Tabela", COL_X + 530, 406, 536, 250, "tableEx", {
            "Values": [campo("Column", "projecao", "mes_nome", rotulo="Mês"),
                       campo("Measure", "projecao", "Vendas observado", rotulo="Observado"),
                       campo("Measure", "projecao", "Vendas projetado", rotulo="Modelo"),
                       campo("Measure", "projecao", "Erro do ajuste pct", rotulo="Erro %")],
        }, titulo("Mês a mês, observado e modelo",
                  "Validado, e mais modesto: leave-one-store-out do perfil sazonal."),
               objetos=celulas_compactas()),

        # A recomendação é uma medida de TEXTO: a frase inteira, com número e ressalva juntos, para
        # não ser possível citar um sem a outra. São ~210 caracteres; a 9pt eles cabem numa linha
        # de 1066px, e a 11pt o cartão cortava justamente o fim — que é onde mora a ressalva.
        cartao("p3Recomendacao", COL_X, 660, COL_W, 52, "cenario_marco", "Recomendacao marco",
               "Recomendação", pt=9, quebrar=True),
    ]
    return pagina_de("projecaoCenario", "3 · Projeção e cenário"), faixa_de_filtros("p3") + visuais


MODELO = REPO_ROOT / "powerbi" / "MallRevenue.SemanticModel" / "definition"


def conferir_referencias() -> list[str]:
    """Every field the report asks for must exist in the TMDL.

    This is the failure mode worth guarding: rename a measure in the model and Power BI does not
    complain — the visual just comes up blank, and a blank visual on page 2 is indistinguishable
    from a visual whose filter matched nothing.
    """
    import re

    oferece: dict[str, set[str]] = {}
    problemas: list[str] = []
    for f in (MODELO / "tables").glob("*.tmdl"):
        txt = f.read_text(encoding="utf-8")
        tabela = re.search(r"^table (\S+)", txt, re.M).group(1)
        colunas = set(re.findall(r"^\tcolumn '?([^'\n]+?)'?$", txt, re.M))
        medidas = set(re.findall(r"^\tmeasure '?(.+?)'? =", txt, re.M))
        # A colisão era invisível para este validador, porque ele unia os dois conjuntos
        # antes de conferir qualquer coisa: `measure r` e `column r` na mesma tabela
        # passavam, e o Power BI recusava o PROJETO INTEIRO ao abrir, com "A medida 'r'
        # não pode ser criada porque já existe uma coluna com o mesmo nome". Conferir a
        # interseção custa uma linha e é a diferença entre o entregável abrir e não abrir.
        colidem = colunas & medidas
        if colidem:
            problemas.append(
                f"{tabela}: medida e coluna com o mesmo nome ({', '.join(sorted(colidem))}) "
                f"— o Power BI recusa o projeto inteiro ao abrir")
        oferece[tabela] = colunas | medidas

    for v in DEF.rglob("visual.json"):
        d = json.loads(v.read_text(encoding="utf-8"))
        for proj in d["visual"].get("query", {}).get("queryState", {}).values():
            for p in proj["projections"]:
                (tipo, corpo), = p["field"].items()
                if tipo == "Aggregation":
                    # `Avg(dim_loja.x)` embrulha a coluna; o que precisa existir no TMDL é a coluna
                    # de dentro. Sem desembrulhar, este validador estouraria em KeyError em vez de
                    # conferir coisa alguma.
                    (tipo, corpo), = corpo["Expression"].items()
                ent = corpo["Expression"]["SourceRef"]["Entity"]
                prop = corpo["Property"]
                if ent not in oferece:
                    problemas.append(f"{v.parent.name}: tabela {ent!r} não existe no TMDL")
                elif prop not in oferece[ent]:
                    problemas.append(f"{v.parent.name}: {ent}[{prop}] ({tipo}) não existe no TMDL")

    ordem = json.loads((DEF / "pages" / "pages.json").read_text(encoding="utf-8"))["pageOrder"]
    problemas += [f"pages.json aponta para página inexistente: {p}"
                  for p in ordem if not (DEF / "pages" / p / "page.json").exists()]
    return problemas


def main() -> int:
    if DEF.exists():
        shutil.rmtree(DEF)

    paginas = [pagina_1(), pagina_2(), pagina_3()]

    def escrever(caminho: Path, conteudo: dict) -> None:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        # UTF-8 sem BOM, como o formato exige.
        caminho.write_text(json.dumps(conteudo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    escrever(RAIZ / "definition.pbir", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0",
        "datasetReference": {"byPath": {"path": "../MallRevenue.SemanticModel"}},
    })
    # `version` NÃO é a versão do schema deste arquivo — é a versão do FORMATO da definição do
    # relatório, e o Power BI Desktop testa igualdade exata contra "2.0.0" para decidir se a pasta
    # `definition/` é PBIR. Com "1.0.0" ele classifica o projeto como PBIR-Legacy, vai procurar
    # `config`/`sections` dentro de `report.json`, não acha, e abre o relatório VAZIO — sem erro
    # nenhum, porque para ele não houve erro: o modelo carrega, e a definição simplesmente não é
    # de um formato que ele saiba desenhar. O `$schema` continua sendo o 1.0.0, que é o `const`
    # exigido pelo próprio schema; os dois números são independentes e essa é a pegadinha.
    # A regex do schema (`^[1-9][0-9]*\.(0|[1-9][0-9]*)\.0$`) aceita os dois, então o gate de
    # schema jamais pegaria isto — quem pega é `test_version_declara_pbir_v2`.
    escrever(DEF / "version.json", {"$schema": S_VERSION, "version": "2.0.0"})
    escrever(DEF / "report.json", {
        "$schema": S_REPORT,
        # `reportVersionAtImport` e `layoutOptimization` NÃO são decoração: os dois estão no
        # `required` do schema acima, e sem eles o Power BI Desktop não abre o projeto — não é
        # visual em branco, é a entrega inteira não abrindo. Saíram daqui uma vez; o que impede a
        # reincidência é `validar_schemas` (abaixo), que roda no fim deste main() e no pytest.
        # "5.61" é o valor que o Desktop escreve para este mesmo tema base (CY24SU10); "None"
        # declara que o relatório não tem layout de celular, que é o caso.
        "themeCollection": {"baseTheme": {
            "name": "CY24SU10",
            "reportVersionAtImport": "5.61",
            "type": "SharedResources",
        }},
        "layoutOptimization": "None",
        "annotations": [{"name": "defaultPage", "value": paginas[0][0]["name"]}],
    })
    escrever(DEF / "pages" / "pages.json", {
        "$schema": S_PAGES,
        "pageOrder": [p["name"] for p, _ in paginas],
        "activePageName": paginas[0][0]["name"],
    })

    total = 0
    for pagina, visuais in paginas:
        pasta = DEF / "pages" / pagina["name"]
        escrever(pasta / "page.json", pagina)
        for v in visuais:
            escrever(pasta / "visuals" / v["name"] / "visual.json", v)
            total += 1
        print(f"  [ok] {pagina['displayName']}  ({len(visuais)} visuais)")

    print(f"\nPBIR escrito: {len(paginas)} páginas, {total} visuais, em powerbi/MallRevenue.Report/")

    problemas = conferir_referencias()
    if problemas:
        print("\nReferências quebradas contra o TMDL:")
        for p in problemas:
            print(f"  - {p}")
        return 1
    print("Todas as referências de campo resolvem contra o modelo TMDL.")

    # A conferência acima é contra o *nosso* invariante (campo existe no modelo). Ela não sabe
    # nada do que a Microsoft exige, porque não lê o schema. Foi exatamente por essa fresta que
    # `report.json` saiu daqui sem duas propriedades obrigatórias.
    return validar_schemas()


if __name__ == "__main__":
    raise SystemExit(main())


# -------------------------------------------------------------------------- #
# o gate: valida o PBIP contra os schemas da Microsoft (ex-src/reporting/pbip_schema.py)
# -------------------------------------------------------------------------- #
PBIP = REPO_ROOT / "powerbi"
SCHEMAS = Path(__file__).resolve().parent / "pbir_schemas"

# Vendored from github.com/microsoft/json-schemas at commit 34356d97, keeping the URL path as the
# directory path — so the mapping below is a prefix strip, not a hand-maintained dictionary that
# could drift from what the files actually declare.
PREFIXO = "https://developer.microsoft.com/json-schemas/"

# Os arquivos de metadata do projeto. Os `.tmdl` são TMDL, não JSON, e não têm schema publicado;
# `dados_apoio/` é CSV gerado e fica fora do git.
EXTENSOES = (".json", ".pbip", ".pbir", ".pbism")


def arquivos() -> list[Path]:
    return sorted(p for p in PBIP.rglob("*")
                  if p.is_file() and p.suffix in EXTENSOES and "dados_apoio" not in p.parts)


def caminho_do_schema(url: str) -> Path | None:
    """A URL declarada vira caminho vendorizado. Fora do prefixo conhecido, não há mapeamento."""
    if not url.startswith(PREFIXO):
        return None
    return SCHEMAS / url[len(PREFIXO):]


def url_do_caminho(caminho: Path) -> str:
    """A inversa. É a chave sob a qual o schema entra no registro."""
    return PREFIXO + caminho.relative_to(SCHEMAS).as_posix()


def registro():
    """Todos os schemas vendorizados, indexados pela URL que cada um teria na web.

    Isto não é otimização, é o que mantém o gate offline. Os schemas de `report`, `page` e
    `visualContainer` referenciam `semanticQuery` e `formattingObjectDefinitions` por caminho
    relativo; sem registro, `jsonschema` resolve esses `$ref` **baixando da internet**. Um gate que
    depende de rede não vale num clone limpo — e, pior, muda de veredito sem ninguém commitar nada.

    Sem `retrieve=`, um `$ref` que não esteja aqui levanta `Unresolvable` em vez de virar download
    silencioso: fechar o mundo é o ponto.
    """
    from referencing import Registry, Resource
    from referencing.jsonschema import DRAFT7

    return Registry().with_resources([
        (url_do_caminho(f), Resource.from_contents(
            json.loads(f.read_text(encoding="utf-8-sig")), default_specification=DRAFT7))
        for f in sorted(SCHEMAS.rglob("schema.json"))
    ])


def validar(alvos: list[Path] | None = None) -> list[str]:
    """Retorna uma linha por violação. Lista vazia é o único resultado que vale como aprovado."""
    from jsonschema.validators import validator_for
    from referencing.exceptions import Unresolvable

    reg = registro()
    problemas: list[str] = []
    for f in alvos if alvos is not None else arquivos():
        # Fora do repo quando o teste valida uma cópia mutada em tmp_path — aí o nome basta.
        rel = (f.relative_to(REPO_ROOT).as_posix()
               if f.is_relative_to(REPO_ROOT) else f.name)
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            problemas.append(f"{rel}: JSON inválido — {exc}")
            continue

        url = doc.get("$schema")
        if not url:
            problemas.append(f"{rel}: sem '$schema'; não há contra o que validar")
            continue

        caminho = caminho_do_schema(url)
        if caminho is None or not caminho.exists():
            problemas.append(
                f"{rel}: schema não vendorizado — {url}\n"
                f"      baixe-o para src/reporting/pbir_schemas/{url[len(PREFIXO):] if caminho else '…'}")
            continue

        schema = json.loads(caminho.read_text(encoding="utf-8-sig"))
        validador = validator_for(schema)(schema, registry=reg)
        try:
            erros = sorted(validador.iter_errors(doc), key=lambda e: list(e.absolute_path))
        except Unresolvable as exc:
            # Um `$ref` para fora da árvore vendorizada. Sem isto viraria download; aqui vira
            # violação, e o conserto é baixar o schema que falta.
            problemas.append(f"{rel}: $ref fora da árvore vendorizada — {exc}")
            continue
        for erro in erros:
            onde = "/".join(str(x) for x in erro.absolute_path) or "(raiz)"
            problemas.append(f"{rel}: {onde}: {erro.message}")
    return problemas


def validar_schemas() -> int:
    alvos = arquivos()
    problemas = validar(alvos)
    if problemas:
        print(f"O PBIP viola o schema que ele mesmo declara ({len(problemas)} violação(ões)):\n")
        for p in problemas:
            print(f"  - {p}")
        print("\nUm projeto que viola o schema não abre no Power BI Desktop.")
        return 1
    print(f"{len(alvos)} arquivo(s) do PBIP validam contra o schema declarado por cada um.")
    return 0
