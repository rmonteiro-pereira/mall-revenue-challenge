"""O painel React não pode ter número próprio.

A tese do projeto é *afirmação = medição*. Um número digitado num componente React
é uma afirmação sem medição — o mesmo defeito que o guardrail existe para pegar no
agente, em outra camada. Estes testes travam a propriedade que sustenta a frase:
**todo valor que o painel exibe veio de um artefato**, e a igualdade é conferida
contra o arquivo de origem, não contra uma cópia.

Não constroem nada pesado: `construir()` só lê e reempacota.
"""

from __future__ import annotations

import hashlib
import json
import subprocess

import pytest

from src.reporting import painel
from src.reporting.semantica import modelo_semantico
from src.reporting.sources import FonteAusente, read_csv, read_json


@pytest.fixture(scope="module")
def dados() -> dict:
    try:
        return painel.construir()
    except FonteAusente as e:
        pytest.skip(f"artefato ausente, o painel não recalcula nada: {e}")


@pytest.fixture(scope="module")
def operacao() -> dict:
    try:
        return painel.construir_operacao()
    except FonteAusente as e:
        pytest.skip(f"artefato ausente, a tela de operação não recalcula nada: {e}")


def test_a_fonte_e_anunciada(dados):
    """Rodapé discreto não serve: ler número sintético achando que é do empregador
    é o defeito que este campo evita, e a interface precisa dele para gritar."""
    assert dados["fonte"]["rotulo"] in {"real", "sintetico"}
    assert dados["fonte"]["sintetico"] is (dados["fonte"]["rotulo"] != "real")
    assert dados["fonte"]["descricao"]


def test_a_tabela_inteira_vai_para_o_cliente(dados):
    """O gráfico troca de estimador sem ida ao servidor — só dá se o dado bruto
    estiver lá. Filtrar aqui tiraria do painel o que o torna interativo."""
    assert len(dados["tabela"]) == len(read_csv("fato"))
    assert len(dados["lojas"]) == len({r["loja"] for r in read_csv("fato")})
    linha = dados["tabela"][0]
    for m in painel.METRICAS:
        assert m["chave"] in linha, m["chave"]


def test_nenhum_valor_do_pca_e_reescrito(dados):
    origem = read_json("pca")
    for escala in dados["pca"]["escalas"]:
        bloco = origem[escala["chave"]]
        assert escala["var_explicada"] == bloco["var_explicada"]
        assert escala["cargas_pc1"] == bloco["cargas_pc1"]


def test_nenhum_valor_da_elasticidade_e_reescrito(dados):
    origem = read_json("elasticidade")
    e = dados["elasticidade"]
    assert e["elasticidade"] == origem["elasticidade"]
    assert e["ic95"] == origem["ic95"]
    assert e["com_fe_mes"] == origem["elasticidade_com_fe_mes"]
    assert e["corr_por_loja"] == origem["corr_por_loja"]


def test_as_duas_leituras_do_loso_vao_juntas(dados):
    """Publicar só uma delas seria esconder o achado.

    Tirar o vazamento de nível AUMENTA a vantagem do modelo sazonal: o vazamento
    estava SUBESTIMANDO o ganho, não fabricando-o. É o oposto do que a intuição diz,
    e some se a tela mostrar só uma das linhas.
    """
    v = dados["validacao"]
    assert v["baseline"] and v["sazonal"] and v["sem_vazamento"]

    origem = read_json("validacao")
    com = (origem["baseline_mae_pct"] if "baseline_mae_pct" in origem
           else origem["baseline_sem_sazonalidade"]["mae_pct"])
    sem = origem["sem_vazamento_de_nivel"]
    ganho_com = com - origem["sazonal"]["linear"]["mae_pct"]
    ganho_sem = sem["baseline_mae_pct"] - sem["sazonal_mae_pct"]
    assert ganho_sem > ganho_com, (
        "o achado é que o ganho AUMENTA sem o vazamento; se esta desigualdade "
        "inverter, a leitura publicada no painel deixou de valer")


def test_os_tres_motivos_do_aluguel_chegam_inteiros(dados):
    origem = read_json("diag_aluguel")
    assert len(dados["aluguel"]["motivos"]) == len(origem["motivos"])
    for saida, entrada in zip(dados["aluguel"]["motivos"], origem["motivos"]):
        assert saida["motivo"] == entrada["motivo"]
        assert saida["leitura"] == entrada["leitura"]


def test_serializa_sem_perder_nada(dados):
    """O destino é um .json lido por `import` no bundle — se não serializa, o build
    quebra tarde, no Vite, e não aqui."""
    assert json.loads(json.dumps(dados, ensure_ascii=False)) == dados


def test_o_painel_publica_a_base_montada_seja_qual_for():
    """A base do desafio é PÚBLICA, e o painel publica o que estiver montado.

    Este teste substitui um que afirmava o contrário. A versão anterior exigia que a
    fonte real fosse para um caminho gitignored, e travava uma premissa que eu tinha
    inventado: tratei o dado do empregador como confidencial sem que ninguém tivesse
    dito isso. O dono do projeto foi explícito — o dado não tem restrição, e é ELE
    que deve aparecer.

    O estrago do desenho antigo não era teórico: com `data/raw/` presente, o gerador
    escrevia o painel real num arquivo ignorado e deixava o `dados.json` versionado
    com o substituto. O dashboard publicado mostrava o número errado, e o teste
    chamava isso de proteção.

    O que sobrevive daquele desenho está no teste `test_a_fonte_e_anunciada`: a tela
    diz de qual base os números saíram. Isso continua valendo — não para esconder o
    real, mas para ninguém ler número sintético achando que é do cliente no dia em
    que `data/raw/` não estiver lá.
    """
    assert painel.destino_para("real") == painel.destino_para("sintetico")
    assert painel.destino_para("real").name == "dados.json"

    ignorados = (painel.REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "dados.real.json" not in ignorados, (
        "sobrou regra de ignore do desenho antigo: ela faria o entregável publicado "
        "divergir em silêncio do dado montado")


# ---------------------------------------------------------------- tela de operação
#
# A segunda tela é DESCRITIVA: filtro cruzado sobre as 120 observações, mais o
# pipeline à mostra. Os testes aqui travam as mesmas duas propriedades da narrativa —
# nenhum número próprio, fonte real fora do caminho versionado — e mais uma que só
# ela tem: **o que a tela chama de qualidade é medição de agora, não selo**.


def test_a_operacao_publica_a_base_montada_seja_qual_for():
    """Mesma regra da narrativa, e aqui ela inverteu com mais força.

    Esta tela carrega as 120 linhas OBSERVAÇÃO A OBSERVAÇÃO. Era o argumento que eu
    usava para escondê-la com mais zelo ainda — e virou o argumento contrário assim
    que a premissa caiu. Se o dado é o entregável, o detalhe dele é o que prova a
    entrega: um revisor técnico consegue conferir cada agregado contra a linha que o
    produziu, e é isso que separa esta tela de uma captura de tela bonita.
    """
    assert (painel.destino_operacao_para("real")
            == painel.destino_operacao_para("sintetico"))
    assert painel.destino_operacao_para("real").name == "dados.json"


def test_o_dicionario_e_o_modelo_semantico_do_agente(operacao):
    """As métricas não são uma lista da CH-4: são as do mundo fechado do agente.

    Se a CH-3 acrescentar uma métrica e esta tela não mostrar, a tela passa a
    descrever um sistema que não existe mais — que é o defeito que `semantica.py`
    inteiro existe para evitar.
    """
    modelo = modelo_semantico()
    chaves_agente = list(modelo["METRICAS"])
    assert [m["chave"] for m in operacao["dicionario"]["metricas"]] == chaves_agente
    for m in operacao["dicionario"]["metricas"]:
        assert m["rotulo"] == modelo["METRICAS"][m["chave"]]
    assert [a["chave"] for a in operacao["dicionario"]["agregacoes"]] == list(
        modelo["AGREGACOES"])


def test_a_operacao_proibida_viaja_com_a_razao(operacao):
    """`_SEM_SOMA` é a peça que interessa, e ela não vale nada sem o motivo colado.

    Mostrar "soma: proibida" ensina que o botão não funciona. Mostrar a razão ensina
    por que somar uma razão entre lojas não é uma quantidade — e é essa frase, e não
    o bloqueio, que é a governança.
    """
    sem_soma = modelo_semantico()["_SEM_SOMA"]
    for m in operacao["dicionario"]["metricas"]:
        proibida = m["proibida"]
        if m["chave"] not in sem_soma:
            assert proibida is None
            continue
        assert proibida["operacao"] == "soma"
        assert proibida["razao"] == sem_soma[m["chave"]]
        assert "soma" not in m["permitidas"], (
            "a agregação proibida não pode continuar na lista das permitidas")


def test_a_tabela_da_operacao_carrega_as_cinco_metricas(operacao):
    """Três colunas do CSV e duas razões derivadas, no grão loja-mês."""
    fato = read_csv("fato")
    assert len(operacao["tabela"]) == len(fato)
    linha = operacao["tabela"][0]
    for chave in modelo_semantico()["METRICAS"]:
        assert chave in linha, chave
        assert isinstance(linha[chave], float)
    # a razão é a do próprio par (loja, mês), não a de um agregado
    assert linha["vendas_por_visitante"] == pytest.approx(
        linha["vendas_m2"] / linha["fluxo_mil"], rel=1e-3)
    assert linha["aluguel_pct_vendas"] == pytest.approx(
        100.0 * linha["aluguel_m2"] / linha["vendas_m2"], rel=1e-3)


def test_qualidade_e_medicao_e_nao_selo(operacao):
    """Um selo verde constante dá exatamente a garantia que não tem.

    O placar precisa ser a contagem dos resultados, e cada checagem precisa carregar
    o valor OBTIDO. Se algum dia `n_ok` deixar de ser derivado das checagens, a tela
    volta a poder mostrar 14/14 com uma checagem vermelha na lista.
    """
    q = operacao["qualidade"]
    assert q["n"] == len(q["checagens"])
    assert q["n_ok"] == sum(1 for c in q["checagens"] if c["ok"])
    assert q["tudo_ok"] is (q["n_ok"] == q["n"])
    assert all(c["descricao"] for c in q["checagens"])
    # a checagem de contagem tem que refletir o arquivo, não uma constante
    contagem = next(c for c in q["checagens"] if c["nome"].startswith("row count"))
    assert str(len(read_csv("fato"))) in contagem["detalhe"]


def test_procedencia_recomputa_o_sha256(operacao):
    """Publicar o hash que o arquivo diz de si mesmo não prova nada."""
    p = operacao["procedencia"]
    if not p["origem"]:
        pytest.skip("sem manifesto de procedência nesta árvore")
    bruto = (painel.REPO_ROOT / p["origem"]).read_bytes()
    assert p["sha256_conferido"] == hashlib.sha256(bruto).hexdigest()
    assert p["sha256_confere"] is (p["sha256_conferido"] == p["sha256_declarado"])


def test_o_placar_do_contrato_degrada_dizendo_que_nao_sabe(monkeypatch):
    """Sem o virtualenv da CH-1 o verificador não roda — e aí a tela DIZ isso.

    O que não pode acontecer é a tela inventar um placar, ou mostrar 0/36 como se
    fosse resultado. `disponivel: false` obriga o componente a tratar o caso.
    """
    def explode(*_a, **_k):
        raise OSError("pandas ausente")

    monkeypatch.setattr(subprocess, "run", explode)
    bloco = painel._contrato()
    assert bloco["disponivel"] is False
    assert bloco["motivo"]
    assert "checagens" not in bloco


def test_operacao_serializa_sem_perder_nada(operacao):
    assert json.loads(json.dumps(operacao, ensure_ascii=False)) == operacao


# --------------------------------------------------------------------------- #
# a soma de fluxo não pode se apresentar como público do shopping
# --------------------------------------------------------------------------- #
def test_nenhum_entregavel_rotula_a_soma_de_fluxo_como_visitantes():
    """Terceira ocorrência do mesmo defeito, em três telas diferentes.

    `_SEM_SOMA["fluxo_mil"]` declara proibido somar o fluxo das 10 lojas — a mesma
    pessoa entra em várias, então a soma conta gente repetida — e `policy.py` RECUSA a
    pergunta. Mesmo assim a soma saiu publicada três vezes: no cartão "Visitantes do
    ano (mil)" do Power BI, na coluna de segmento da página 2, e como KPI acima da
    dobra do dashboard HTML, rotulado "visitantes".

    O guarda é sobre o RÓTULO, não sobre o número. A soma continua sendo um fato
    legítimo do livro (é âncora de conferência); o que ela não pode é sair prometendo
    um público que a base não mede.
    """
    import re
    from pathlib import Path

    alvos = [Path("src/reporting/templates/dashboard.html.tmpl"),
             Path("src/reporting/templates/RELATORIO.md.tmpl")]
    # `fluxo_total` perto da palavra "visitante" é a assinatura do defeito. Comentário
    # de template não conta — é justamente onde a proibição está escrita.
    perto = re.compile(r"\{\{\s*fluxo_total\s*\}\}[^<\n]{0,120}visitante", re.IGNORECASE)

    for alvo in alvos:
        if not alvo.exists():                       # pragma: no cover
            continue
        texto = alvo.read_text(encoding="utf-8")
        sem_comentarios = re.sub(r"<!--.*?-->", "", texto, flags=re.S)
        achado = perto.search(sem_comentarios)
        assert achado is None, (
            f"{alvo}: a soma de fluxo aparece rotulada como visitantes "
            f"({achado.group(0)[:80]!r}) — é o número que policy.py recusa responder")
