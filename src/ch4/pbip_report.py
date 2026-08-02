"""Generate the PBIR report definition of the PBIP project.

    python -m src.ch4.pbip_report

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

RAIZ = REPO_ROOT / "powerbi" / "MallRevenue.Report"
DEF = RAIZ / "definition"

S = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
S_PAGE = f"{S}/page/1.0.0/schema.json"
S_VISUAL = f"{S}/visualContainer/1.0.0/schema.json"
S_PAGES = f"{S}/pagesMetadata/1.0.0/schema.json"
S_REPORT = f"{S}/report/1.0.0/schema.json"
S_VERSION = f"{S}/versionMetadata/1.0.0/schema.json"

LARGURA, ALTURA = 1280, 720


def campo(tipo: str, entidade: str, propriedade: str) -> dict:
    """A field reference. `tipo` is Measure or Column; the shape is the same for both."""
    return {
        "field": {
            tipo: {
                "Expression": {"SourceRef": {"Entity": entidade}},
                "Property": propriedade,
            }
        },
        "queryRef": f"{entidade}.{propriedade}",
        "nativeQueryRef": propriedade,
    }


def visual(nome: str, x: int, y: int, w: int, h: int, tipo: str,
           projecoes: dict | None = None, objetos: dict | None = None) -> dict:
    v: dict = {"visualType": tipo}
    if projecoes:
        v["query"] = {"queryState": {papel: {"projections": campos}
                                     for papel, campos in projecoes.items()}}
    if objetos:
        v["objects"] = objetos
    return {
        "$schema": S_VISUAL,
        "name": nome,
        "position": {"x": x, "y": y, "width": w, "height": h, "z": 0},
        "visual": v,
    }


def titulo(texto: str) -> dict:
    return {"title": [{"properties": {"text": {"expr": {"Literal": {"Value": f"'{texto}'"}}},
                                      "show": {"expr": {"Literal": {"Value": "true"}}}}}]}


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


def cartao(nome: str, x: int, y: int, w: int, h: int, entidade: str, medida: str) -> dict:
    return visual(nome, x, y, w, h, "card",
                  {"Values": [campo("Measure", entidade, medida)]}, titulo(medida))


# --------------------------------------------------------------------- páginas

def pagina_1() -> tuple[dict, list[dict]]:
    pagina = {
        "$schema": S_PAGE, "name": "visaoExecutiva", "displayName": "1 · Visão executiva",
        "displayOption": "FitToPage", "width": LARGURA, "height": ALTURA,
    }
    visuais = [
        texto_livre("p1Titulo", 16, 12, 900, 56, [
            [("Como o ano se comporta — e onde está o buraco", 20, True)]]),
        cartao("p1CardVendas", 16, 76, 240, 130, "fato_loja_mes", "Vendas por m2 media"),
        cartao("p1CardFluxo", 268, 76, 240, 130, "fato_loja_mes", "Fluxo mil"),
        cartao("p1CardAluguel", 520, 76, 240, 130, "dim_loja", "Aluguel pct das vendas"),
        cartao("p1CardPior", 772, 76, 240, 130, "serie_mensal", "Pior mes"),
        cartao("p1CardMelhor", 1024, 76, 240, 130, "serie_mensal", "Melhor mes"),
        visual("p1Linha", 16, 220, 1248, 300, "lineChart", {
            "Category": [campo("Column", "serie_mensal", "mes_nome")],
            "Y": [campo("Measure", "serie_mensal", "Indice de vendas"),
                  campo("Measure", "serie_mensal", "Indice de fluxo")],
        }, titulo("Índice mensal — 1,0 é a média do ano. Março é o vale, e é o único mês sem evento.")),
        texto_livre("p1Receita", 16, 532, 1248, 172, [
            [("Receita, nas duas acepções. ", 11, True),
             ("A base traz R$/m² e não traz a área de cada loja; sem área não existe R$ total. "
              "Todos os números desta página são por m², que é o que foi medido.", 11, False)],
            [("Sob a premissa de área de config/store_areas.json, o shopping arrecada em aluguel e as "
              "lojas faturam os valores das medidas marcadas «premissa» — trocar aquele arquivo muda "
              "os dois, proporcionalmente. Área (GLA) por loja encabeça a lista de dados que "
              "pediríamos.", 11, False)],
            [("Evento e mês são a mesma variável: 12 eventos para 12 meses, um por mês. Um visual de "
              "vendas por evento descreve quando o ano vende, não o efeito de cada evento.", 11, False)],
        ]),
    ]
    return pagina, visuais


def pagina_2() -> tuple[dict, list[dict]]:
    pagina = {
        "$schema": S_PAGE, "name": "entreDentro", "displayName": "2 · O que o agrupado esconde",
        "displayOption": "FitToPage", "width": LARGURA, "height": ALTURA,
    }
    visuais = [
        texto_livre("p2Titulo", 16, 12, 1000, 56, [
            [("Por que «aluguel alto = vendas altas» é a leitura errada", 20, True)]]),
        visual("p2Dispersao", 16, 76, 620, 400, "scatterChart", {
            "Category": [campo("Column", "dim_loja", "loja")],
            "X": [campo("Column", "dim_loja", "aluguel_m2_medio")],
            "Y": [campo("Column", "dim_loja", "vendas_m2_media")],
            "Size": [campo("Column", "dim_loja", "fluxo_mil_medio")],
        }, titulo("Dez lojas. A reta que sobe é o que engana — Joias Elegance é o ponto no alto, "
                  "com a menor bolha: maior venda/m² e menor fluxo do shopping.")),
        visual("p2Correlacoes", 648, 76, 616, 400, "clusteredColumnChart", {
            "Category": [campo("Column", "correlacoes", "par")],
            "Series": [campo("Column", "correlacoes", "estimador")],
            "Y": [campo("Measure", "correlacoes", "Correlacao r")],
        }, titulo("A mesma correlação, dois estimadores — as duas leituras trocam de lugar")),
        texto_livre("p2Motivos", 16, 492, 1248, 212, [
            [("Por que o aluguel não é alavanca — três motivos independentes.", 12, True)],
            [("1. É atributo de loja. ", 11, True),
             ("Varia cerca de dez vezes mais entre lojas do que dentro da mesma loja ao longo do ano. "
              "Identifica qual loja é; quase não se move dentro dela.", 11, False)],
            [("2. A seta aponta ao contrário. ", 11, True),
             ("É aluguel percentual — roda entre 7% e 10% das vendas. O aluguel segue as vendas, "
              "por contrato.", 11, False)],
            [("3. O resto é calendário. ", 11, True),
             ("Um degrau contratual único em julho, que cai no semestre mais forte. Removendo a média "
              "por loja E por semestre, a correlação dentro da loja praticamente desaparece.", 11, False)],
        ]),
    ]
    return pagina, visuais


def pagina_3() -> tuple[dict, list[dict]]:
    pagina = {
        "$schema": S_PAGE, "name": "projecaoCenario", "displayName": "3 · Projeção e cenário",
        "displayOption": "FitToPage", "width": LARGURA, "height": ALTURA,
    }
    visuais = [
        texto_livre("p3Premissa", 16, 12, 1248, 130, [
            [("Esta página é extrapolação estruturada, não previsão validada.", 13, True)],
            [("Há um único ciclo de 12 meses: cada efeito de mês vem de UMA observação. Não existe ano "
              "de holdout, e não há como validar novembro/dezembro treinando em janeiro–setembro, "
              "porque o evento não existe na janela.", 11, False)],
            [("O que foi validado é outra coisa, e mais modesta: sob leave-one-store-out, o perfil "
              "sazonal erra pouco numa loja que o modelo nunca viu, contra um baseline sem "
              "sazonalidade. Isso diz que a sazonalidade é comum às lojas — não que o próximo ano "
              "será assim.", 11, False)],
        ]),
        visual("p3Projecao", 16, 154, 620, 330, "lineChart", {
            "Category": [campo("Column", "projecao", "mes_nome")],
            "Y": [campo("Measure", "projecao", "Vendas observado"),
                  campo("Measure", "projecao", "Vendas projetado")],
        }, titulo("Observado vs modelo. O ajuste é quase perfeito — e é ajuste dentro da amostra "
                  "sobre um ano liso, não acurácia de previsão.")),
        visual("p3Cenario", 648, 154, 400, 330, "columnChart", {
            "Category": [campo("Column", "cenario_marco", "lift_fluxo_pct")],
            "Y": [campo("Measure", "cenario_marco", "Ganho RS por m2")],
        }, titulo("Campanha em março: ganho em R$/m² por aumento de fluxo")),
        visual("p3Slicer", 1060, 154, 204, 330, "slicer", {
            "Values": [campo("Column", "cenario_marco", "lift_fluxo_pct")],
        }, titulo("Aumento de fluxo (%)")),
        cartao("p3Recomendacao", 16, 500, 1248, 120, "cenario_marco", "Recomendacao marco"),
        texto_livre("p3Ressalva", 16, 632, 1248, 72, [
            [("A elasticidade vem de variação sazonal do fluxo. Supor que fluxo trazido por campanha "
              "gasta como fluxo sazonal é extrapolação — e o achado «eventos trazem gente, não "
              "ticket» (vendas por visitante em novembro e dezembro abaixo da média anual) sugere que "
              "o ticket induzido tende a ser igual ou menor, não maior.", 10, False)],
        ]),
    ]
    return pagina, visuais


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
    escrever(DEF / "version.json", {"$schema": S_VERSION, "version": "1.0.0"})
    escrever(DEF / "report.json", {
        "$schema": S_REPORT,
        # `reportVersionAtImport` e `layoutOptimization` NÃO são decoração: os dois estão no
        # `required` do schema acima, e sem eles o Power BI Desktop não abre o projeto — não é
        # visual em branco, é a entrega inteira não abrindo. Saíram daqui uma vez; o que impede a
        # reincidência é `pbip_schema.py`, que roda no fim deste main() e no pytest.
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
    from .pbip_schema import main as conferir_schema

    return conferir_schema()


if __name__ == "__main__":
    raise SystemExit(main())
