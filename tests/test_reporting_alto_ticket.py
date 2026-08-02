"""A loja de alto ticket é uma propriedade do dado, não um nome no código.

O defeito que estes testes travam foi real e caro: `src/reporting/` tinha "Joias Elegance" cravado em
cinco arquivos. Na base do empregador essa é de fato a loja de maior venda/m² com o menor fluxo do
shopping. No substituto sintético a permutação perfil→nome é sorteada da seed — de propósito, para
o substituto não transcrever a identidade das lojas do cliente —, e o gráfico passou a apontar a
seta para "Joias Elegance" enquanto o ponto no alto com a menor bolha era outra loja. O entregável
narrava a loja errada, com confiança.

Três propriedades, e a terceira é a que importa:

1. a loja é **descoberta** — o mesmo código acha nomes diferentes em bases diferentes;
2. nenhum módulo da CH-4 conhece o nome de loja nenhuma;
3. quando **nenhuma loja tem a propriedade**, nada é nomeado: o gráfico degrada para anotação
   genérica e os fatos recusam-se a resolver. Apontar para a segunda melhor candidata seria
   exatamente o defeito de origem, com outro nome.
"""

from __future__ import annotations

import ast
import re

import pytest

from src.reporting.charts_dash import dispersao_lojas
from src.reporting.facts import (
    MARGEM_MIN,
    POS_FLUXO_MAX,
    Livro,
    PropriedadeAusente,
    alto_ticket_confirmado,
    loja_alto_ticket,
)
from src.reporting.render import RenderIncompleto, render_text
from src.reporting.sources import REPO_ROOT

# `pbip_report.py` entrou nesta lista porque tinha o mesmo defeito com outra roupa: o título do
# gráfico de dispersão da página 2 nomeava a loja de alto ticket em literal Python, e esse literal
# vira texto dentro do JSON do Power BI. O gerador é determinístico por contrato
# (`test_gerador_reemite_exatamente_o_que_esta_commitado`), então nem cabia trocar o nome cravado
# por uma consulta ao dado: o título passou a descrever a forma do gráfico, e quem é a loja o
# próprio visual escreve, lendo do modelo.
MODULOS = ["facts.py", "charts_dash.py", "conferir_contrato.py", "dashboard.py", "pbip_report.py"]


def _linha(loja: str, aluguel: float, vendas: float, fluxo: float, pct: float = 8.5) -> dict:
    return {
        "loja": loja,
        "aluguel_m2_medio": aluguel,
        "vendas_m2_media": vendas,
        "fluxo_mil_medio": fluxo,
        "aluguel_pct_vendas": pct,
    }


def _livro(dim: list[dict]) -> Livro:
    """Um Livro que lê a dim injetada em vez do disco — o teste não depende de qual base montada."""
    livro = Livro()
    livro._cache["dim"] = dim
    return livro


# A forma das duas bases reais: um ponto muito acima e muito à esquerda em fluxo, e nove no pelotão.
SUSTENTA = [
    _linha("Alfa", 194.98, 2612.09, 5.22),    # razão 500 — a candidata
    _linha("Beta", 148.33, 1851.88, 7.63),    # razão 243 — a segunda
    _linha("Gama", 171.08, 2040.55, 8.76),
    _linha("Delta", 121.14, 1363.02, 6.26),
    _linha("Epsilon", 100.62, 972.27, 5.34),
]

# A forma do snapshot sintético antigo (.bench/base-sintetica): quem tem a maior razão não é quem
# vende mais por m², e a folga sobre a segunda é estreita.
NAO_SUSTENTA = [
    _linha("Alfa", 149.17, 1952.53, 5.19),    # razão 376 — maior razão, mas só 4ª em vendas/m²
    _linha("Beta", 195.62, 2603.81, 8.04),    # razão 324 — a maior venda/m²
    _linha("Gama", 168.32, 2253.81, 8.36),
    _linha("Delta", 172.32, 2120.04, 10.17),
    _linha("Epsilon", 122.42, 1373.71, 5.80),
]


# ---------------------------------------------------------------- 1. a loja é descoberta

def test_descobre_a_loja_pela_propriedade_e_nao_pelo_nome():
    achado = loja_alto_ticket(_livro(SUSTENTA))
    assert achado.confirmada
    assert achado.loja == "Alfa"
    assert achado.pos_vendas == 1
    assert achado.pos_fluxo == 1
    assert achado.razao == pytest.approx(2612.09 / 5.22, rel=1e-6)


def test_a_mesma_funcao_acha_outra_loja_quando_o_dado_muda():
    """A permutação perfil→nome do gerador é o cenário real: o perfil anda, o nome não segue.

    Se este teste passar com o nome cravado em qualquer lugar, é porque o nome não é lido do dado.
    """
    permutado = [dict(r) for r in SUSTENTA]
    for r in permutado:
        r["loja"] = {"Alfa": "Ômega", "Beta": "Alfa"}.get(r["loja"], r["loja"])
    assert loja_alto_ticket(_livro(permutado)).loja == "Ômega"


def test_a_razao_e_que_decide_nao_so_vendas_nem_so_fluxo():
    """Ordenar só por vendas/m² pega a loja movimentada de ticket alto; só por fluxo, a loja
    pequena e fraca. Nas duas armadilhas a resposta certa continua sendo a mesma loja."""
    achado = loja_alto_ticket(_livro(SUSTENTA))
    por_vendas = max(SUSTENTA, key=lambda r: r["vendas_m2_media"])["loja"]
    por_fluxo = min(SUSTENTA, key=lambda r: r["fluxo_mil_medio"])["loja"]
    assert achado.loja == por_vendas == por_fluxo == "Alfa"
    # e a folga sobre a segunda é o que autoriza dizer "ela sozinha puxa a reta"
    assert achado.margem > MARGEM_MIN


def test_a_anotacao_do_grafico_nomeia_a_loja_que_veio_do_dado():
    svg = dispersao_lojas(_livro(SUSTENTA))
    rotulos = re.findall(r'font-weight="700"[^>]*>([^<]+)</text>', svg)
    assert rotulos == ["Alfa"]
    assert "Alfa está em destaque" in svg          # a aria-label também
    assert "Joias Elegance" not in svg


def test_o_rotulo_segue_o_ponto_em_vez_de_supor_o_canto_direito():
    """Com o nome cravado, a loja também estava cravada no canto: aluguel máximo, ancorada à
    esquerda. Descoberta, ela pode ter o menor aluguel da base — e o rótulo tem de virar, senão sai
    da moldura."""
    esquerda = [
        _linha("Alfa", 80.0, 3000.0, 4.0),      # alto ticket E aluguel mais baixo do shopping
        _linha("Beta", 200.0, 1500.0, 9.0),
        _linha("Gama", 180.0, 1400.0, 8.0),
        _linha("Delta", 160.0, 1300.0, 7.0),
    ]
    marca = re.search(r'<text[^>]*font-weight="700"[^>]*>Alfa</text>', dispersao_lojas(_livro(esquerda)))
    assert marca and 'text-anchor="start"' in marca.group(0)
    assert float(re.search(r'x="([\d.]+)"', marca.group(0)).group(1)) >= 64   # dentro da margem


# ---------------------------------------------------------------- 2. nenhum nome cravado

def _codigo_executavel(texto: str) -> list[tuple[int, str]]:
    """As linhas que o interpretador roda — sem docstring e sem comentário.

    A distinção não é cosmética. Documentar *por que* o defeito existiu ("na base do empregador ela
    se chama X") é o que impede alguém de reintroduzi-lo; escrever esse mesmo nome numa comparação
    é o defeito. O gate tem de morder no segundo caso e calar no primeiro, senão vira pressão para
    apagar a explicação.
    """
    docs: set[int] = set()
    for no in ast.walk(ast.parse(texto)):
        if not isinstance(no, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        corpo = getattr(no, "body", None)
        if (corpo and isinstance(corpo[0], ast.Expr)
                and isinstance(corpo[0].value, ast.Constant)
                and isinstance(corpo[0].value.value, str)):
            docs.update(range(corpo[0].lineno, corpo[0].end_lineno + 1))
    return [
        (n, linha) for n, linha in enumerate(texto.splitlines(), 1)
        if n not in docs and not linha.lstrip().startswith("#")
    ]


def test_nenhum_modulo_da_ch4_conhece_o_nome_de_uma_loja():
    """O gate que impede a reincidência. Um nome de loja no código destes arquivos volta a ser uma
    constante do universo — e volta a narrar a loja errada na base em que ela não existe."""
    nomes = [r["loja"] for r in Livro().dim]
    reincidencias = []
    for modulo in MODULOS:
        texto = (REPO_ROOT / "src" / "reporting" / modulo).read_text(encoding="utf-8")
        for n, linha in _codigo_executavel(texto):
            for nome in nomes:
                if nome in linha:
                    reincidencias.append(f"{modulo}:{n} {linha.strip()[:80]}")
    assert not reincidencias, "nome de loja em código da CH-4:\n" + "\n".join(reincidencias)


def test_o_gate_de_nome_cravado_realmente_morde():
    """Um gate que não falha não é gate. Este confere que o de cima pega o defeito de origem."""
    fonte = 'x = 1\ndef f():\n    """Joias Elegance na docstring é explicação."""\n    return "Joias Elegance"\n'
    linhas = _codigo_executavel(fonte)
    assert [n for n, l in linhas if "Joias Elegance" in l] == [4]


# ---------------------------------------------------------------- 3. degradação

def test_quando_nenhuma_loja_tem_a_propriedade_a_escolha_nao_e_confirmada():
    achado = loja_alto_ticket(_livro(NAO_SUSTENTA))
    assert not achado.confirmada
    assert achado.loja == "Alfa"          # a candidata continua acessível para diagnóstico
    assert "não tem a maior venda/m²" in achado.motivo
    assert f"{MARGEM_MIN:.2f}×" in achado.motivo


def test_o_grafico_degrada_em_vez_de_apontar_para_a_loja_errada():
    """O ponto principal: sem loja com a propriedade, nenhum ponto ganha destaque nem rótulo,
    e o gráfico diz por quê. Uma seta para a segunda melhor candidata é o defeito de origem."""
    svg = dispersao_lojas(_livro(NAO_SUSTENTA))
    assert re.findall(r'font-weight="700"[^>]*>([^<]+)</text>', svg) == []
    assert "nenhuma loja isola alto ticket e baixo tráfego nesta base" in svg
    assert "Nenhuma loja concentra alto ticket e baixo tráfego" in svg   # aria-label
    for nome in (r["loja"] for r in NAO_SUSTENTA):
        assert f">{nome}<" not in svg


def test_o_fato_recusa_se_a_resolver_em_vez_de_nomear_a_candidata():
    with pytest.raises(PropriedadeAusente) as exc:
        alto_ticket_confirmado(_livro(NAO_SUSTENTA))
    assert "nenhuma loja concentra alto ticket" in str(exc.value).lower()


def test_o_render_reporta_a_propriedade_ausente_em_vez_de_escrever_a_loja_errada():
    livro = _livro(NAO_SUSTENTA)
    with pytest.raises(RenderIncompleto) as exc:
        render_text("A loja de alto ticket é {{alto_ticket_loja}}.", livro)
    mensagem = str(exc.value)
    assert "propriedade não se sustenta" in mensagem
    assert "alto_ticket_loja" in mensagem
    for nome in (r["loja"] for r in NAO_SUSTENTA):
        assert nome not in mensagem.split("nenhuma loja concentra")[0]


def test_fluxo_zerado_nao_vira_divisao_por_zero_nem_loja_fantasma():
    degenerada = [_linha("Alfa", 100.0, 2000.0, 0.0), _linha("Beta", 90.0, 1000.0, 0.0)]
    achado = loja_alto_ticket(_livro(degenerada))
    assert not achado.confirmada
    assert achado.loja is None


def test_o_limite_de_posicao_em_fluxo_morde():
    """`POS_FLUXO_MAX` é "o menor ou quase menor". Uma loja de venda altíssima e fluxo mediano não
    é o fenômeno — e sem este gate a razão sozinha a elegeria."""
    dados = [
        _linha("Alfa", 200.0, 9000.0, 9.0),   # maior venda/m², maior razão, mas fluxo alto
        _linha("Beta", 150.0, 1500.0, 5.0),
        _linha("Gama", 140.0, 1400.0, 6.0),
        _linha("Delta", 130.0, 1300.0, 7.0),
        _linha("Epsilon", 120.0, 1200.0, 8.0),
    ]
    achado = loja_alto_ticket(_livro(dados))
    assert achado.loja == "Alfa"
    assert achado.pos_fluxo > POS_FLUXO_MAX
    assert not achado.confirmada
    assert "menores fluxos" in achado.motivo
