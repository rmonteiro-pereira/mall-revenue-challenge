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

from src.ch4 import pbip_schema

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
    assert len(pbip_schema.arquivos()) == 27, "27 = 3 ponteiros + report + version + pages + 3 páginas + 18 visuais"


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
    from src.ch4 import pbip_report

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
