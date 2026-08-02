"""O PBIP commitado tem que validar contra o schema que ele mesmo declara — e o gate que afirma
isso tem que ser capaz de reprovar.

O defeito que originou este arquivo: `powerbi/MallRevenue.Report/definition/report.json` foi
commitado sem `layoutOptimization` e sem `themeCollection.baseTheme.reportVersionAtImport`. Os dois
estão no `required` do schema declarado na primeira linha do próprio arquivo. O Power BI Desktop
recusava abrir o projeto: a entrega do dashboard não existia, e nada no repo dizia isso.

Havia checagem de PBIP antes — `pbip_report.conferir_referencias()` — e ela passava, porque confere
campo do relatório contra o TMDL e nunca lê o schema da Microsoft. Um teste que só afirmasse "o
arquivo de hoje valida" repetiria essa classe de erro: passaria por acidente no dia em que o
validador parasse de validar. Por isso metade deste arquivo reintroduz o defeito e exige a
reprovação.
"""

from __future__ import annotations

import json
import shutil

import pytest

from src.reporting import pbip_report as pbip_schema

# Import duro, não `importorskip`: `jsonschema` está declarado no extra `dev` do pyproject e o CI
# roda `uv sync --all-extras`. Um gate que se auto-pula quando a dependência falta é a mesma falha
# que este arquivo existe para fechar — verde por não ter olhado.

REPORT_JSON = pbip_schema.PBIP / "MallRevenue.Report" / "definition" / "report.json"
VISUAL_JSON = (pbip_schema.PBIP / "MallRevenue.Report" / "definition" / "pages"
               / "visaoExecutiva" / "visuals" / "p1Linha" / "visual.json")


# ---------------------------------------------------------------- o estado bom

def test_pbip_commitado_valida_contra_o_schema_declarado():
    assert pbip_schema.validar() == []


def test_todo_arquivo_de_metadata_foi_coberto():
    """Cobertura por construção. Se a descoberta parar de achar arquivos, o teste acima passa a
    afirmar 'nenhum problema em nenhum arquivo' — verdadeiro e inútil."""
    achados = {p.name for p in pbip_schema.arquivos()}
    assert {"MallRevenue.pbip", "definition.pbir", "definition.pbism",
            "report.json", "version.json", "pages.json"} <= achados
    assert len(pbip_schema.arquivos()) == 48, "48 = 3 ponteiros + report + version + pages + 3 páginas + 39 visuais"


# ------------------------------------------------------- o gate sabe reprovar

def _copia_mutada(tmp_path, mutar, origem=None):
    """Grava em tmp_path uma cópia do arquivo com `mutar` aplicado. Os arquivos versionados não
    são tocados — um teste que suja a árvore de trabalho é um teste que ninguém roda duas vezes."""
    origem = origem or REPORT_JSON
    doc = json.loads(origem.read_text(encoding="utf-8"))
    mutar(doc)
    alvo = tmp_path / origem.name
    alvo.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return alvo


@pytest.mark.parametrize("nome,mutar,esperado", [
    # Os dois defeitos reais, um por vez.
    ("sem layoutOptimization",
     lambda d: d.pop("layoutOptimization"),
     "'layoutOptimization' is a required property"),
    ("sem reportVersionAtImport",
     lambda d: d["themeCollection"]["baseTheme"].pop("reportVersionAtImport"),
     "'reportVersionAtImport' is a required property"),
    # E a vizinhança: valor fora do enum e propriedade desconhecida também têm que morder, senão
    # o gate estaria conferindo presença de chave e não conformidade.
    ("layoutOptimization com valor inventado",
     lambda d: d.update(layoutOptimization="Nenhum"),
     "Nenhum"),
    ("propriedade que o schema não conhece",
     lambda d: d.update(layoutOptimisation="None"),
     "layoutOptimisation"),
])
def test_o_gate_reprova_o_defeito_reintroduzido(tmp_path, nome, mutar, esperado):
    problemas = pbip_schema.validar([_copia_mutada(tmp_path, mutar)])
    assert problemas, f"o gate passou com {nome} — não é gate"
    assert any(esperado in p for p in problemas), problemas


def test_o_gate_morde_dentro_de_um_visual(tmp_path):
    """`visual.json` é o tipo de arquivo cuja validação atravessa `$ref` para outros schemas
    (`semanticQuery`, `formattingObjectDefinitions`). Se a resolução desses `$ref` estivesse quebrada
    ou vazia, os 18 visuais validariam por não estarem sendo olhados de verdade."""
    def sujar(d):
        d["position"]["x"] = "dezesseis"       # o schema quer número

    problemas = pbip_schema.validar([_copia_mutada(tmp_path, sujar, VISUAL_JSON)])
    assert problemas, "o gate não olhou dentro do visual"
    assert any("position/x" in p for p in problemas), problemas


def test_referencia_entre_schemas_resolve_offline():
    """Os `$ref` cruzados resolvem do disco. Sem registro, `jsonschema` os baixaria da internet: o
    gate passaria a depender de rede e poderia mudar de veredito sem commit nenhum."""
    import socket

    from referencing.exceptions import Unresolvable

    real = socket.socket

    def recusar(*a, **k):
        raise OSError("o gate de schema tentou usar a rede")

    socket.socket = recusar
    try:
        assert pbip_schema.validar() == []
    except Unresolvable as exc:
        pytest.fail(f"$ref não resolvido a partir da árvore vendorizada: {exc}")
    finally:
        socket.socket = real


def test_cada_schema_vendorizado_esta_sob_o_caminho_da_propria_url():
    """O mapeamento URL→arquivo é strip de prefixo. Se um schema fosse salvo no diretório errado,
    o `$id` dele deixaria de bater com a URL sob a qual ele entra no registro, e os `$ref` que
    apontam para ele parariam de resolver — de novo, silenciosamente."""
    schemas = sorted(pbip_schema.SCHEMAS.rglob("schema.json"))
    assert schemas, "árvore de schemas vazia"
    for f in schemas:
        doc = json.loads(f.read_text(encoding="utf-8-sig"))
        assert doc["$id"] == pbip_schema.url_do_caminho(f), f


def test_os_dois_defeitos_juntos_sao_o_estado_que_nao_abria(tmp_path):
    """O report.json exatamente como estava commitado quando o Desktop recusava o projeto."""
    def como_estava(d):
        d.pop("layoutOptimization")
        d["themeCollection"]["baseTheme"].pop("reportVersionAtImport")

    problemas = pbip_schema.validar([_copia_mutada(tmp_path, como_estava)])
    assert len(problemas) == 2, problemas


# --------------------------------------------- schema desconhecido não é 'ok'

def test_schema_nao_vendorizado_reprova_em_vez_de_pular(tmp_path):
    """A falha de gate mais silenciosa possível: um arquivo novo com `$schema` que ninguém baixou
    passar por 'nada a validar'. Aqui isso é violação."""
    alvo = tmp_path / "bookmarks.json"
    alvo.write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
                   "bookmarksMetadata/1.0.0/schema.json",
        "items": [],
    }), encoding="utf-8")
    problemas = pbip_schema.validar([alvo])
    assert any("não vendorizado" in p for p in problemas), problemas


def test_arquivo_sem_schema_reprova(tmp_path):
    alvo = tmp_path / "report.json"
    alvo.write_text(json.dumps({"themeCollection": {}}), encoding="utf-8")
    assert any("sem '$schema'" in p for p in pbip_schema.validar([alvo]))


def test_url_fora_do_dominio_da_microsoft_nao_resolve(tmp_path):
    """`caminho_do_schema` faz strip de prefixo sobre um caminho de disco. Uma URL de outro
    domínio não pode virar leitura de arquivo arbitrário."""
    assert pbip_schema.caminho_do_schema("https://exemplo.invalido/schema.json") is None
    assert pbip_schema.caminho_do_schema("file:///etc/passwd") is None


# --------------------------------------------------- o gerador reemite o certo

def test_gerador_reemite_exatamente_o_que_esta_commitado(tmp_path, monkeypatch):
    """Se o gerador e o arquivo commitado divergirem, um dos dois está obsoleto. Este teste é o que
    faz o conserto ser no gerador em vez de na mão — editar report.json sem editar
    `pbip_report.py` volta a quebrar na próxima regeração."""
    from src.reporting import pbip_report

    original = pbip_report.DEF
    espelho = tmp_path / "MallRevenue.Report" / "definition"
    shutil.copytree(original, espelho)

    monkeypatch.setattr(pbip_report, "RAIZ", tmp_path / "MallRevenue.Report")
    monkeypatch.setattr(pbip_report, "DEF", espelho)
    assert pbip_report.main() == 0

    for gerado in sorted(espelho.rglob("*.json")):
        commitado = original / gerado.relative_to(espelho)
        assert commitado.exists(), f"o gerador escreve {gerado.name}, que não está commitado"
        assert gerado.read_bytes() == commitado.read_bytes(), \
            f"{gerado.relative_to(espelho)} commitado diverge do que o gerador emite hoje"


# --------------------------------------------------------------------------- #
# TMDL: o gate de JSON não olhava para cá, e era aqui que o projeto quebrava
# --------------------------------------------------------------------------- #
def _tmdls():
    from src.reporting.sources import REPO_ROOT

    return sorted((REPO_ROOT / "powerbi").rglob("*.tmdl"))


def test_descricao_tmdl_nao_fica_orfa():
    """`///` é a DESCRIÇÃO do objeto seguinte; linha vazia entre os dois a orfana.

    Defeito real, e o mais caro do projeto até aqui: `relationships.tmdl` tinha três
    linhas `///` de comentário de projeto seguidas de uma linha em branco. O Power BI
    Desktop recusava o PBIP INTEIRO com

        TMDL Format Error: Parsing error type - InvalidLineType
        Detailed error - Unexpected line type: Empty!
        Document - './relationships'   Line Number - 4

    e abria em branco. O requisito do enunciado nomeia Power BI; o entregável não
    carregava, e nenhum teste via — os 14 testes de PBIP validam JSON contra os
    schemas da Microsoft, e TMDL não é JSON.

    Comentário livre é `//`. `///` só antes do objeto que ele descreve.
    """
    orfas = []
    for f in _tmdls():
        linhas = f.read_text(encoding="utf-8").splitlines()
        for i, linha in enumerate(linhas):
            if not linha.strip().startswith("///"):
                continue
            seguinte = linhas[i + 1] if i + 1 < len(linhas) else ""
            if seguinte.strip() == "":
                orfas.append(f"{f.name}:{i + 1}: {linha.strip()[:70]}")
    assert not orfas, (
        "descrição /// seguida de linha vazia — o Power BI Desktop recusa o projeto "
        "inteiro:\n  " + "\n  ".join(orfas))


def test_tmdl_nao_tem_comentario_de_barra_dupla_no_topo():
    """`//` não existe no nível do TMDL — só dentro das expressões M.

    O segundo erro do Power BI, depois de consertado o primeiro. Trocar o `///`
    órfão por `//` parecia o conserto óbvio e não é:

        Unexpected line type: Other!   Document './relationships'   Line Number 1
        Line - '// Só estes dois, ambos unidirecionais…'

    TMDL tem UMA forma de comentário, `///`, e ela é a descrição do objeto que vem
    logo abaixo — sem linha vazia no meio. Comentário solto não cabe na gramática.

    A distinção que este teste faz é entre os dois níveis: dentro de `source = let
    … in …` o conteúdo é M (Power Query), onde `//` É válido, e o repositório tem 10
    desses, todos indentados. O que não pode existir é `//` em coluna zero.
    """
    ruins = []
    for f in _tmdls():
        for i, linha in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if linha.startswith("//") and not linha.startswith("///"):
                ruins.append(f"{f.name}:{i}: {linha[:70]}")
    assert not ruins, (
        "comentário `//` no nível do TMDL — o Power BI recusa o projeto inteiro. "
        "Use `///` colado ao objeto que ele descreve, ou tire o texto do arquivo:\n  "
        + "\n  ".join(ruins))


def test_relationships_nao_tem_descricao():
    """`relationship` não aceita `description` — nem colada ao objeto.

    O TERCEIRO erro do Power BI, depois de consertados os dois anteriores. Colar a
    `///` no objeto (que é o conserto certo em `table` e `column`) produz:

        Property 'description' is unknown and is not expected in the situation
        it appears.

    Tabela, coluna, medida e expressão têm descrição; relacionamento não tem. A
    justificativa de por que existem só dois relacionamentos mora em
    `docs/POWERBI-IMPORT.md` §6, que é onde ela cabe.
    """
    from src.reporting.sources import REPO_ROOT

    arq = (REPO_ROOT / "powerbi" / "MallRevenue.SemanticModel" / "definition"
           / "relationships.tmdl")
    if not arq.is_file():
        pytest.skip("relationships.tmdl não existe neste worktree")
    com_descricao = [f"{i}: {l.strip()[:70]}"
                     for i, l in enumerate(arq.read_text(encoding="utf-8").splitlines(), 1)
                     if l.strip().startswith("///")]
    assert not com_descricao, (
        "`///` em relationships.tmdl — o Power BI recusa o projeto inteiro com "
        "\"Property 'description' is unknown\":\n  " + "\n  ".join(com_descricao))


def test_tmdl_indenta_com_tab():
    """O TMDL é sensível a indentação e o parser da Microsoft espera TAB.

    Espaço no lugar de tab não dá erro de sintaxe: gera outro `InvalidLineType` no
    meio do arquivo, com número de linha que não ajuda. Conferir aqui custa nada.
    """
    com_espaco = []
    for f in _tmdls():
        for i, linha in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if linha.startswith(" ") and linha.strip():
                com_espaco.append(f"{f.name}:{i}: {linha[:60]!r}")
    assert not com_espaco, "linhas indentadas com espaço:\n  " + "\n  ".join(com_espaco)
