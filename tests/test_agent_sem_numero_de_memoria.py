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
