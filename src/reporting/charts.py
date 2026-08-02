"""Inline SVG for the slide, drawn from the tidy files.

The charts are generated rather than drawn by hand for the same reason the prose is templated: a
coordinate typed by hand is a number without a source. Every point here is scaled straight from
`serie_mensal.csv` and `correlacoes.csv`, so a regenerated dataset moves the ink.

Palette: categorical slots 1 and 2 of the reference palette (blue `#2a78d6`, orange `#eb6834`) on
the light surface `#fcfcfb` — validated all-pairs, worst CVD ΔE 24.7 (protan), normal-vision 33.6,
both clear of the gates. The slide prints, so it is light-mode only and carries no hover layer;
identity is never colour-alone — both charts are direct-labelled as well as legended.
"""

from __future__ import annotations

from html import escape

from .facts import Livro

# Uma lógica de cor só para os dois gráficos, porque eles dividem a mesma folha:
#   azul   = vendas, o resultado que se quer mover
#   laranja = fluxo e, no gráfico 2, a leitura correta (dentro da loja) — é a mesma tese
#   cinza  = a leitura que engana (agrupado)
# Sem isso o azul significaria "vendas" num gráfico e "estimador agrupado" no outro, e a cor
# deixaria de seguir a entidade. O cinza é fill de baixo contraste, então as quatro barras levam
# rótulo direto — a regra de relevo, não cor sozinha.
#
# As cores saem como custom properties do CSS com valor de reserva. O SVG é embutido na página, e
# assim herda o tema dela: o slide, que é impresso, fixa os valores claros; o dashboard troca os
# mesmos nomes no modo escuro sem que este módulo saiba que modo escuro existe. Aberto sozinho,
# fora de qualquer página, o SVG ainda desenha — o valor de reserva é o passo validado do modo claro.
def _cor(nome: str, reserva: str) -> str:
    return f"var(--viz-{nome}, {reserva})"


SERIE_1 = _cor("serie-1", "#2a78d6")   # slot 1 — vendas
SERIE_2 = _cor("serie-2", "#eb6834")   # slot 2 — fluxo / leitura within
CINZA = _cor("cinza", "#a8a69f")       # a leitura agrupada
INK = _cor("ink", "#0b0b0b")
INK_2 = _cor("ink-2", "#52514e")
MUTED = _cor("muted", "#898781")
GRID = _cor("grid", "#e1e0d9")
EIXO = _cor("eixo", "#c3c2b7")
SURF = _cor("surf", "#fcfcfb")
DESTAQUE = _cor("destaque", "#fdf0e9")  # faixa atrás de Março


def _fmt(valor: float, casas: int = 2) -> str:
    return f"{valor:.{casas}f}".replace(".", ",")


# ------------------------------------------------------------------ índice mensal

def indice_mensal(livro: Livro) -> str:
    linhas = sorted(livro.serie, key=lambda r: r["mes_num"])
    vendas = [r["indice_vendas"] for r in linhas]
    fluxo = [r["indice_fluxo"] for r in linhas]
    rotulos = [str(r["mes_nome"])[:3] for r in linhas]

    W, H = 760, 234
    ml, mr, mt, mb = 46, 108, 20, 40
    pw, ph = W - ml - mr, H - mt - mb

    lo, hi = min(vendas + fluxo), max(vendas + fluxo)
    pad = (hi - lo) * 0.16
    lo, hi = lo - pad, hi + pad

    def x(i: int) -> float:
        return ml + (i + 0.5) * (pw / 12)

    def y(v: float) -> float:
        return mt + ph - (v - lo) / (hi - lo) * ph

    out: list[str] = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" '
        f'aria-label="Índice mensal de vendas e de fluxo, 12 meses, média anual = 1,0. '
        f'Março é o menor dos dois." xmlns="http://www.w3.org/2000/svg">',
        f'<rect width="{W}" height="{H}" fill="{SURF}"/>',
    ]

    # faixa de destaque atrás de Março — o assunto do slide
    banda = pw / 12
    out.append(
        f'<rect x="{x(2) - banda / 2:.1f}" y="{mt}" width="{banda:.1f}" height="{ph}" '
        f'fill="{DESTAQUE}"/>'
    )

    # grade recessiva
    for tick in (0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4):
        if not lo <= tick <= hi:
            continue
        destaque = abs(tick - 1.0) < 1e-9
        out.append(
            f'<line x1="{ml}" y1="{y(tick):.1f}" x2="{ml + pw}" y2="{y(tick):.1f}" '
            f'stroke="{EIXO if destaque else GRID}" stroke-width="1" '
            f'{"stroke-dasharray=\"4 3\"" if destaque else ""}/>'
        )
        out.append(
            f'<text x="{ml - 10}" y="{y(tick) + 4:.1f}" text-anchor="end" font-size="12" '
            f'fill="{MUTED}" style="font-variant-numeric:tabular-nums">{_fmt(tick, 1)}</text>'
        )
    out.append(
        f'<text x="{ml + pw}" y="{y(1.0) - 8:.1f}" text-anchor="end" font-size="12" '
        f'fill="{INK_2}">média anual</text>'
    )

    # séries
    for valores, cor in ((fluxo, SERIE_2), (vendas, SERIE_1)):
        d = " ".join(f"{'M' if i == 0 else 'L'}{x(i):.1f},{y(v):.1f}" for i, v in enumerate(valores))
        out.append(f'<path d="{d}" fill="none" stroke="{cor}" stroke-width="2" '
                   f'stroke-linejoin="round" stroke-linecap="round"/>')

    # marcadores só onde há leitura: Março, Novembro, Dezembro
    for i in (2, 10, 11):
        for valores, cor in ((fluxo, SERIE_2), (vendas, SERIE_1)):
            out.append(f'<circle cx="{x(i):.1f}" cy="{y(valores[i]):.1f}" r="4.5" fill="{cor}" '
                       f'stroke="{SURF}" stroke-width="2"/>')

    # Rótulos diretos no fim da linha — identidade sem depender de cor. Em dezembro as duas séries
    # quase encostam, então os rótulos são afastados até caberem lado a lado sem colidir.
    yv, yf = y(vendas[11]), y(fluxo[11])
    if abs(yv - yf) < 17:
        meio = (yv + yf) / 2
        yv, yf = (meio + 8.5, meio - 8.5) if yv > yf else (meio - 8.5, meio + 8.5)
    for rotulo, yy, cor in (("Vendas/m²", yv, SERIE_1), ("Fluxo", yf, SERIE_2)):
        out.append(f'<circle cx="{ml + pw + 14}" cy="{yy:.1f}" r="4" fill="{cor}"/>')
        out.append(f'<text x="{ml + pw + 23}" y="{yy + 4.5:.1f}" font-size="13" '
                   f'font-weight="600" fill="{INK}">{rotulo}</text>')

    # eixo x
    out.append(f'<line x1="{ml}" y1="{mt + ph}" x2="{ml + pw}" y2="{mt + ph}" '
               f'stroke="{EIXO}" stroke-width="1"/>')
    for i, rot in enumerate(rotulos):
        marco = i == 2
        out.append(
            f'<text x="{x(i):.1f}" y="{mt + ph + 18}" text-anchor="middle" font-size="12" '
            f'font-weight="{600 if marco else 400}" fill="{INK if marco else MUTED}">{escape(rot)}</text>'
        )

    # a anotação que carrega o slide
    ax, ay = x(2), y(min(vendas[2], fluxo[2]))
    out.append(f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="17" fill="none" stroke="{SERIE_2}" '
               f'stroke-width="2" stroke-dasharray="3 3"/>')
    out.append(
        f'<text x="{ax + 26:.1f}" y="{ay + 16:.1f}" font-size="12.5" fill="{INK}">'
        f'<tspan font-weight="700">Março</tspan>'
        f'<tspan fill="{INK_2}"> — único mês sem evento</tspan></text>'
    )
    out.append("</svg>")
    return "\n".join(out)


# ------------------------------------------------------------------ correlações

def correlacoes(livro: Livro) -> str:
    pares = [
        ("Vendas × aluguel", "corr_aluguel_pooled", "corr_aluguel_within_media"),
        ("Vendas × fluxo", "corr_fluxo_pooled", "corr_fluxo_within_media"),
    ]

    W, H = 430, 234
    ml, mr, mt, mb = 12, 12, 24, 56
    pw, ph = W - ml - mr, H - mt - mb

    def y(v: float) -> float:
        return mt + ph - v * ph

    # O aria-label sai dos MESMOS fatos que desenham as barras. Estava digitado à mão, e
    # errado: dizia 0,86/0,53/0,51/0,95 enquanto as barras do próprio SVG mostravam
    # 0,881/0,497/0,478/0,967. Um gráfico que se contradiz internamente já seria ruim; o
    # que torna isto grave é que quem usa leitor de tela recebe SÓ o rótulo — para essa
    # pessoa, o número errado não é uma segunda opinião, é o dado. E a §8 do relatório
    # afirma que nenhum número dele foi digitado.
    def _texto(token: str) -> str:
        return livro.get(token).texto

    descricoes = "; ".join(
        f"{rotulo}: {_texto(tok_pooled)} agrupado contra {_texto(tok_within)} dentro da loja"
        for rotulo, tok_pooled, tok_within in pares
    )
    out = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" '
        f'aria-label="Correlação com as vendas sob dois estimadores. {descricoes}. '
        f'As duas leituras trocam de lugar." xmlns="http://www.w3.org/2000/svg">',
        f'<rect width="{W}" height="{H}" fill="{SURF}"/>',
    ]

    for tick in (0.0, 0.5, 1.0):
        out.append(f'<line x1="{ml}" y1="{y(tick):.1f}" x2="{ml + pw}" y2="{y(tick):.1f}" '
                   f'stroke="{GRID}" stroke-width="1"/>')

    largura_grupo = pw / 2
    bw = 62
    for gi, (rotulo, tok_pool, tok_within) in enumerate(pares):
        centro = ml + largura_grupo * (gi + 0.5)
        for bi, (token, cor) in enumerate(((tok_pool, CINZA), (tok_within, SERIE_2))):
            v = livro.get(token).valor
            # 2px de folga entre barras adjacentes: o vão é a superfície, não uma borda
            bx = centro - bw - 1 + bi * (bw + 2)
            altura = ph - (y(v) - mt)
            out.append(
                f'<path d="M{bx:.1f},{mt + ph:.1f} L{bx:.1f},{y(v) + 4:.1f} '
                f'Q{bx:.1f},{y(v):.1f} {bx + 4:.1f},{y(v):.1f} '
                f'L{bx + bw - 4:.1f},{y(v):.1f} Q{bx + bw:.1f},{y(v):.1f} {bx + bw:.1f},{y(v) + 4:.1f} '
                f'L{bx + bw:.1f},{mt + ph:.1f} Z" fill="{cor}"/>'
            )
            out.append(
                f'<text x="{bx + bw / 2:.1f}" y="{y(v) - 9:.1f}" text-anchor="middle" '
                f'font-size="17" font-weight="700" fill="{INK}" '
                f'style="font-variant-numeric:tabular-nums">{_fmt(v)}</text>'
            )
            del altura
        out.append(f'<text x="{centro:.1f}" y="{mt + ph + 22:.1f}" text-anchor="middle" '
                   f'font-size="13" font-weight="600" fill="{INK}">{escape(rotulo)}</text>')

    out.append(f'<line x1="{ml}" y1="{mt + ph}" x2="{ml + pw}" y2="{mt + ph}" '
               f'stroke="{EIXO}" stroke-width="1"/>')

    # legenda — sempre presente com duas séries
    ly = mt + ph + 46
    for i, (cor, texto) in enumerate(((CINZA, "entre lojas (agrupado)"), (SERIE_2, "dentro de cada loja"))):
        lx = ml + i * 196
        out.append(f'<rect x="{lx}" y="{ly - 9}" width="11" height="11" rx="2.5" fill="{cor}"/>')
        out.append(f'<text x="{lx + 17}" y="{ly}" font-size="12.5" fill="{INK_2}">{escape(texto)}</text>')

    out.append("</svg>")
    return "\n".join(out)
