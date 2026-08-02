"""Nenhum algarismo entregue ao usuário pode sair da memória de quem escreveu a frase.

Esta é a afirmação central do projeto, e ela tinha um furo que atravessava a própria
defesa que a sustenta.

`guardrail.coletar_permitidos` recolhe numerais de dentro das **strings** do payload
para a lista de permitidos. Isso é deliberado e certo: o agente precisa poder repetir um
número que a ressalva já traz. Mas significa que **um literal digitado numa ressalva
autoriza a si mesmo** — o verificador de proveniência vê um algarismo com origem, e a
origem é a memória de quem escreveu.

Foi o que aconteceu com `"+3.43%"` em `tools.py`: transcrição manual de uma medição da
base do empregador, entregue como fato em qualquer base. Sobre a fixture o degrau real é
3,38%; sobre o substituto sintético é outro. A frase afirmava um número que **não existe
no dado que o agente está servindo**, e o guardrail a carimbava.

O segundo teste cobre a mesma família por outro caminho: texto de recusa que afirma a
ORIGEM do dado. `policy.py` dizia "ajuste dentro da amostra sobre dados sintéticos e
lisos" mesmo quando `_fonte.json` diz `empregador`. O texto de recusa não consulta
procedência, então qualquer adjetivo sobre a origem ali é chute com cara de fato.
"""

from __future__ import annotations

import re

import pytest

from src.agent import policy, tools
from src.agent.loader import Repositorio


@pytest.fixture(scope="module")
def repo_fixture() -> Repositorio:
    r = Repositorio(forcar_fixture=True)
    r.fato
    return r


def test_o_degrau_de_julho_e_medido_na_base_servida(repo_fixture):
    """O valor tem de sair de `repo.fato`, não de um literal."""
    medido = tools._degrau_de_julho(repo_fixture)
    assert medido is not None

    df = repo_fixture.fato
    esperado = 100.0 * (
        df.loc[df["mes_num"] >= 7, "aluguel_m2"].mean()
        / df.loc[df["mes_num"] <= 6, "aluguel_m2"].mean() - 1.0)
    assert medido == pytest.approx(esperado)


def test_a_ressalva_do_aluguel_nao_cita_numero_de_outra_base(repo_fixture):
    """O numeral entregue tem de ser o da base servida.

    Reintroduzir o defeito é voltar a escrever `+3.43%` na frase: sobre a fixture,
    cujo degrau é 3,38%, este teste passa a reprovar nomeando os dois números.
    """
    saida = tools.query_data(repo_fixture, "aluguel_m2", agregacao="media")
    frases = [r for r in saida.get("ressalvas", []) if "reajuste" in r]
    assert frases, "a ressalva do aluguel sumiu"

    medido = round(tools._degrau_de_julho(repo_fixture), 2)
    numerais = [float(n.replace(",", ".")) for n in
                re.findall(r"\+(\d+[.,]\d+)%", frases[0])]
    assert numerais, f"nenhum percentual na ressalva: {frases[0]!r}"
    assert numerais[0] == pytest.approx(medido, abs=0.01), (
        f"a ressalva entrega {numerais[0]}% e a base servida tem {medido}% — "
        f"o número está vindo de outra base")


def test_nenhuma_recusa_afirma_a_origem_do_dado():
    """Texto de recusa é hard-coded e não consulta `_fonte.json`.

    Enquanto ele afirmar que a base é sintética, ele mente toda vez que o pipeline
    roda sobre `data/raw/` — que é o caso da entrega. Descrever o DESENHO da amostra
    (um ciclo, série suave) vale nas duas bases; descrever a ORIGEM, não.
    """
    proibidos = re.compile(r"sintétic|substituto|dados reais|base do empregador",
                           re.IGNORECASE)
    for nome, _, recusa in policy.REGRAS:
        for campo in ("motivo", "alternativa"):
            texto = getattr(recusa, campo, "") or ""
            achado = proibidos.search(texto)
            assert achado is None, (
                f"a recusa {nome!r} afirma a origem do dado ({achado.group(0)!r}) "
                f"num texto que nunca consulta a procedência")


def test_o_guardrail_ainda_permite_repetir_a_ressalva(repo_fixture):
    """O conserto não pode fechar o caminho legítimo.

    `coletar_permitidos` ler numerais de dentro das strings existe para o agente poder
    repetir um número que a ferramenta já entregou. O defeito era o número ser
    inventado, não o mecanismo — se este teste cair, o conserto foi longe demais.
    """
    from src.agent.guardrail import coletar_permitidos

    saida = tools.query_data(repo_fixture, "aluguel_m2", agregacao="media")
    permitidos = coletar_permitidos(saida)
    medido = round(tools._degrau_de_julho(repo_fixture), 2)
    assert any(abs(p - medido) < 0.01 for p in permitidos), (
        "o degrau medido deixou de entrar na lista de permitidos")


# --------------------------------------------------------------------------- #
# paridade dos dois vocabulários de métrica
# --------------------------------------------------------------------------- #
def test_toda_metrica_tem_rotulo_curto():
    """Métrica nova sem irmã em `METRICAS_CURTAS` degrada em silêncio.

    `METRICAS` traz o rótulo longo ("Vendas por m² (R$)") e `METRICAS_CURTAS` o de meio
    de frase ("vendas por m²"), porque o longo em minúsculas fica feio. São dois
    dicionários mantidos à mão, e nada exigia que tivessem as mesmas chaves.

    O modo de falha é o pior: `tools.py` lê `METRICAS_CURTAS[metrica]` na montagem da
    resposta, e um `KeyError` ali é engolido pelo tratamento genérico de `executar` —
    a ferramenta devolve erro e o agente diz que não conseguiu responder, sem que nada
    aponte para a chave que falta. A pessoa que acrescentou a métrica vai procurar o
    defeito no lugar errado.

    Achado da revisão de ontologia (L7). Um assert de três linhas contra um dia de
    depuração é a melhor troca do arquivo inteiro.
    """
    from src.agent.tools import METRICAS, METRICAS_CURTAS

    faltando = set(METRICAS) - set(METRICAS_CURTAS)
    sobrando = set(METRICAS_CURTAS) - set(METRICAS)
    assert not faltando, f"sem rótulo curto: {sorted(faltando)}"
    assert not sobrando, f"rótulo curto sem métrica: {sorted(sobrando)}"


# --------------------------------------------------------------------------- #
# a média entre lojas, e o estimador que o contrato manda declarar
# --------------------------------------------------------------------------- #
def test_media_entre_lojas_declara_que_e_simples(repo_fixture):
    """`_SEM_SOMA` cobre a soma. A média entre lojas não estava coberta por nada.

    Numa métrica POR M², a média simples faz a loja de 40 m² pesar tanto quanto a de
    400. O valor ponderado exigiria a GLA, que esta base não tem — e é justamente o
    erro que um analista comete ANTES de tentar somar. Achado L4 da revisão de ontologia.
    """
    saida = tools.query_data(repo_fixture, "vendas_m2", agregacao="media")
    texto = " ".join(saida.get("ressalvas", []))
    assert "cada loja pesa igual" in texto
    assert "GLA" in texto, "a ressalva tem de nomear o dado que falta"


def test_a_media_de_uma_loja_so_nao_ganha_a_ressalva(repo_fixture):
    """Ressalva que aparece onde não se aplica ensina o leitor a ignorá-la."""
    saida = tools.query_data(repo_fixture, "vendas_m2", agregacao="media",
                             loja="Tech Center")
    assert "cada loja pesa igual" not in " ".join(saida.get("ressalvas", []))


def test_metrica_de_razao_declara_o_estimador(repo_fixture):
    """`docs/CONTRATO.md` manda "diga qual estimador você usa".

    Era o único ponto do sistema que desobedecia o próprio contrato: o agente calcula a
    razão no grão loja-mês e promedia (média das razões); `dim_loja` publica a razão das
    médias. A divergência é < 0,01 p.p. aqui, mas quem recalcular por outro caminho
    encontra outro número e não tem como saber por quê. Achado L5.
    """
    saida = tools.query_data(repo_fixture, "aluguel_pct_vendas", agregacao="media")
    texto = " ".join(saida.get("ressalvas", []))
    assert "média das razões" in texto
    assert "razão das médias" in texto, "as duas leituras têm de ser nomeadas"


def test_a_ressalva_da_soma_nao_diz_por_m2_para_fluxo(repo_fixture):
    """Fluxo não é medido por m², e a frase genérica dizia que era.

    Pior: o acumulado anual de visitas de UMA loja é leitura legítima, e a frase
    sugeria o contrário. Achado L6.
    """
    saida = tools.query_data(repo_fixture, "fluxo_mil", agregacao="soma",
                             loja="Tech Center")
    soma = [r for r in saida.get("ressalvas", []) if "Soma ao longo" in r]
    assert soma, "a ressalva da soma sumiu"
    assert "por m²" not in soma[0], "fluxo não é medido por m²"
    assert "mesma pessoa" in soma[0], "o que não se pode fazer é somar ENTRE lojas"
