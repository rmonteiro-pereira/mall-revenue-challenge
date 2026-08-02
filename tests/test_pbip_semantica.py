"""O Power BI é o quarto consumidor da ontologia, e era o único sem vigia.

Três consumidores do modelo semântico estão amarrados por teste: o relatório lê
`src/agent/tools.py` por AST (`test_ch4_semantica.py`), o README tem a cópia conferida
contra o original, e o dicionário do painel React é comparado com `METRICAS`/`AGREGACOES`.
O modelo TMDL do Power BI não tinha nenhum — `test_pbip_schema.py` valida **sintaxe**
TMDL, nunca semântica.

Foi por essa brecha que passou o defeito que este arquivo existe para impedir: a página
"Visão executiva" publicava um cartão intitulado **"Visitantes do ano (mil)"** ligado à
medida `'Fluxo mil' = SUM(fato_loja_mes[fluxo_mil])` — a soma das 10 lojas × 12 meses.
É exatamente o número que `_SEM_SOMA["fluxo_mil"]` declara proibido e que
`policy.py` RECUSA responder, com a justificativa "somar as 10 lojas conta a mesma
pessoa várias vezes". O projeto afirmava numa tela o que recusava na outra, e a
contradição estava no cartão principal da primeira página.

A regra que estes testes impõem não é "não existe SUM no modelo". Somas existem e têm
função: são âncoras do teste de importação, que detectam corrupção de locale (um valor
100x maior denuncia ponto decimal lido como separador de milhar). A regra é mais
estreita e mais defensável: **uma soma proibida pela ontologia pode existir no modelo,
mas não pode chegar a um visual.**
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from src.agent.tools import _SEM_SOMA

MODELO = Path("powerbi/MallRevenue.SemanticModel/definition/tables")
PAGINAS = Path("powerbi/MallRevenue.Report/definition/pages")

pytestmark = pytest.mark.skipif(
    not MODELO.exists() or not PAGINAS.exists(),
    reason="projeto Power BI (powerbi/) ausente neste clone")

_MEDIDA = re.compile(r"^\s*measure\s+'?([^'=\n]+?)'?\s*=\s*(.+)$", re.M)


def medidas() -> dict[str, str]:
    """Nome da medida -> expressão DAX, de todas as tabelas do modelo."""
    achadas: dict[str, str] = {}
    for tmdl in MODELO.glob("*.tmdl"):
        for nome, expr in _MEDIDA.findall(tmdl.read_text(encoding="utf-8")):
            achadas[nome.strip()] = expr.strip()
    return achadas


def medidas_em_visuais() -> set[str]:
    """As medidas que algum visual de fato consome."""
    usadas: set[str] = set()
    for visual in PAGINAS.rglob("visual.json"):
        dados = json.loads(visual.read_text(encoding="utf-8"))
        for achado in re.finditer(r'"nativeQueryRef":\s*"([^"]+)"',
                                  json.dumps(dados, ensure_ascii=False)):
            usadas.add(achado.group(1))
    return usadas


def test_o_modelo_declara_as_medidas_que_os_visuais_pedem():
    """Guarda de sanidade: sem isto, os outros dois testes passariam por engano.

    Um `nativeQueryRef` apontando para medida inexistente quebraria o relatório no
    Power BI, e aqui faria a busca por soma proibida não encontrar nada — verde por
    ausência, que é o modo de falha que este arquivo inteiro combate.
    """
    declaradas = set(medidas())
    # Colunas também podem ser referenciadas; só conferimos o que casa com uma medida
    # conhecida por nome, e exigimos que ao menos os cartões da visão executiva casem.
    assert "Vendas por m2 media" in declaradas
    assert "Fluxo por loja medio" in declaradas, (
        "a medida que substituiu a soma no cartão de fluxo sumiu do modelo")


@pytest.mark.parametrize("coluna", sorted(_SEM_SOMA))
def test_soma_proibida_pela_ontologia_nao_chega_a_visual(coluna):
    """`_SEM_SOMA` é a fonte da verdade, e ela vive em `src/agent/tools.py`.

    Parametrizar por `_SEM_SOMA` em vez de listar as colunas aqui é deliberado: uma
    proibição nova na ontologia passa a ser cobrada do Power BI automaticamente, sem
    ninguém lembrar de vir editar este arquivo.
    """
    # A referência DAX tem de ser EXATA — `[vendas_m2]`, com os colchetes. A primeira
    # versão aceitava prefixo e acusou `projecao[vendas_m2_observado]`, que é outra
    # coisa: `projecao` tem uma linha por mês e a coluna já é a média entre lojas, então
    # ali o SUM agrega um mês só. A proibição da ontologia é sobre somar `vendas_m2`
    # ENTRE LOJAS; somar meses de uma série já agregada é o acumulado anual, que
    # `tools.py` permite com ressalva. Um guarda que confunde os dois seria abandonado
    # na primeira vez que reprovasse algo correto.
    soma = re.compile(rf"\bSUM\w*\s*\(\s*[\w']*\[{re.escape(coluna)}\]",
                      re.IGNORECASE)
    somadoras = {nome for nome, expr in medidas().items() if soma.search(expr)}
    publicadas = somadoras & medidas_em_visuais()
    assert not publicadas, (
        f"medida(s) {sorted(publicadas)} somam `{coluna}` e chegam a um visual. "
        f"A ontologia proíbe: {_SEM_SOMA[coluna][:120]}…")


def test_o_cartao_de_fluxo_nao_promete_visitantes_do_shopping():
    """O título é metade do defeito — a soma com nome honesto engana menos.

    Este teste é sobre a PROMESSA feita ao leitor, não sobre a fórmula. Um cartão
    chamado "Visitantes do ano" afirma um público total que esta base não mede, e o
    agente recusa dar, mesmo que a medida por trás mudasse.
    """
    cartao = PAGINAS / "visaoExecutiva/visuals/p1CardFluxo/visual.json"
    if not cartao.exists():                       # pragma: no cover - página renomeada
        pytest.skip("cartão de fluxo da visão executiva ausente")
    texto = cartao.read_text(encoding="utf-8")
    assert "Visitantes do ano" not in texto, (
        "o título afirma público total do shopping, que policy.py recusa responder")
    assert "Fluxo por loja medio" in texto


# --------------------------------------------------------------------------- #
# o TMDL precisa ABRIR, e nada testava isso
# --------------------------------------------------------------------------- #
def test_todo_tmdl_do_modelo_esta_em_crlf():
    """O Power BI Desktop recusa abrir o projeto se um `.tmdl` vier em LF.

    Aconteceu: dos dez arquivos do modelo, nove estavam em CRLF e só
    `relationships.tmdl` em LF. O projeto inteiro parou de abrir, e a mensagem não
    aponta o problema — ela diz `Parsing error type InvalidLineType / Unexpected line
    type: Empty!` e cita o número da **linha em branco**, que é consequência e não
    causa. Custou uma investigação inteira, e o primeiro diagnóstico (tirar a linha em
    branco) estava errado: os outros dois arquivos com objetos de topo separados por
    linha em branco abrem sem reclamar — eles só estão em CRLF.

    Este é o único teste do repositório que protege o projeto Power BI de **não abrir**.
    `test_pbip_schema.py` valida os `.json` contra os schemas da Microsoft e confere que
    as referências de campo resolvem, mas o TMDL não é lido por parser nenhum aqui: ele
    é escrito à mão e commitado. Até este teste existir, quem descobria era o Rodrigo,
    abrindo o arquivo.
    """
    problemas = []
    for tmdl in sorted(MODELO.parent.rglob("*.tmdl")):
        bruto = tmdl.read_bytes()
        if not bruto:
            continue
        linhas = bruto.count(b"\n")
        crlf = bruto.count(b"\r\n")
        if linhas != crlf:
            problemas.append(f"{tmdl.name}: {crlf} de {linhas} linhas em CRLF")
    assert not problemas, (
        "arquivo(s) TMDL em LF — o Power BI Desktop não vai abrir o projeto: "
        + "; ".join(problemas))
