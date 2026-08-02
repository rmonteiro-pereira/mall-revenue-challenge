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

from .facts import Livro, loja_alto_ticket, mean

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


# -------------------------------------------------------------------------- #
# os gráficos do dashboard: Charts that only the web dashboard uses. (ex-src/reporting/charts_dash.py)
# -------------------------------------------------------------------------- #
# ------------------------------------------------------------------ dispersão entre lojas

def dispersao_lojas(livro: Livro) -> str:
    """Ten stores, rent/m² against sales/m². The rising cloud is exactly what produces the pooled
    r — and the high-ticket, low-traffic store, top-right with the smallest bubble, is why it
    misleads.

    Which store that is comes from `loja_alto_ticket`, never from a name typed here: on the
    employer's base it is one store, on the synthetic substitute the profile→name permutation is
    drawn from the seed and it is another. When no store holds the property, the chart draws the
    ten bubbles with no highlight and says so in the corner — an arrow pointing at the wrong store
    would narrate a finding the data does not contain.
    """
    lojas = sorted(livro.dim, key=lambda r: r["aluguel_m2_medio"])
    xs = [r["aluguel_m2_medio"] for r in lojas]
    ys = [r["vendas_m2_media"] for r in lojas]
    fs = [r["fluxo_mil_medio"] for r in lojas]
    achado = loja_alto_ticket(livro)
    destaque = achado.loja if achado.confirmada else None

    W, H = 620, 380
    ml, mr, mt, mb = 64, 20, 16, 48
    pw, ph = W - ml - mr, H - mt - mb
    x0, x1 = min(xs) * 0.86, max(xs) * 1.08
    y0, y1 = min(ys) * 0.86, max(ys) * 1.10
    f0, f1 = min(fs), max(fs)

    def px(v: float) -> float:
        return ml + (v - x0) / (x1 - x0) * pw

    def py(v: float) -> float:
        return mt + ph - (v - y0) / (y1 - y0) * ph

    def raio(v: float) -> float:
        return 7 + (v - f0) / (f1 - f0) * 15

    if destaque:
        # A frase descreve a posição medida, não uma posição lembrada: a loja é a 1ª em vendas/m²
        # (logo, o ponto mais alto) e a pos_fluxo-ésima menor em fluxo (logo, uma das bolhas
        # menores). Dizer "no alto à direita" seria supor que ela também tem o maior aluguel.
        bolha = "a menor bolha" if achado.pos_fluxo == 1 else f"a {achado.pos_fluxo}ª menor bolha"
        legenda = (f'{escape(destaque)} está em destaque: é o ponto mais alto, a maior venda por m² '
                   f'do shopping, e {bolha} de {achado.n_lojas}.')
    else:
        legenda = ('Nenhuma loja concentra alto ticket e baixo tráfego nesta base, então nenhuma '
                   'está destacada.')

    out = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" '
        f'aria-label="Dispersão das {len(lojas)} lojas: aluguel por m² na horizontal, vendas por m² '
        f'na vertical, tamanho da bolha pelo fluxo de visitantes. {legenda}" '
        f'xmlns="http://www.w3.org/2000/svg">',
        f'<rect width="{W}" height="{H}" fill="{SURF}"/>',
    ]
    for i in range(5):
        gy = mt + ph * i / 4
        out.append(f'<line x1="{ml}" y1="{gy:.1f}" x2="{ml + pw}" y2="{gy:.1f}" stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<text x="{ml - 10}" y="{gy + 4:.1f}" text-anchor="end" font-size="11" fill="{MUTED}" '
                   f'style="font-variant-numeric:tabular-nums">{_fmt(y1 - (y1 - y0) * i / 4, 0)}</text>')

    for loja, x, y, f in zip([r["loja"] for r in lojas], xs, ys, fs):
        alvo = loja == destaque
        out.append(f'<circle cx="{px(x):.1f}" cy="{py(y):.1f}" r="{raio(f):.1f}" '
                   f'fill="{SERIE_2 if alvo else SERIE_1}" fill-opacity="{0.95 if alvo else 0.5}" '
                   f'stroke="{SURF}" stroke-width="2"/>')
        if alvo:
            # O rótulo segue o ponto: a loja não é sempre a mesma nem sempre está no canto direito.
            # Ancorar sempre à esquerda jogaria o nome para fora da moldura numa base em que ela
            # tenha aluguel baixo, e prender o y ao topo o esconderia atrás da margem.
            direita = px(x) > ml + pw / 2
            tx = px(x) + (-14 if direita else 14)
            ty = max(py(y) - raio(f) - 9, mt + 12)
            out.append(f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="{"end" if direita else "start"}" '
                       f'font-size="12.5" font-weight="700" fill="{INK}">{escape(loja)}</text>')

    out.append(f'<line x1="{ml}" y1="{mt + ph}" x2="{ml + pw}" y2="{mt + ph}" stroke="{EIXO}" stroke-width="1"/>')
    out.append(f'<text x="{ml + pw / 2:.1f}" y="{H - 10}" text-anchor="middle" font-size="12" fill="{INK_2}">'
               f'Aluguel por m² — média da loja →</text>')
    out.append(f'<text x="16" y="{mt + ph / 2:.1f}" font-size="12" fill="{INK_2}" text-anchor="middle" '
               f'transform="rotate(-90 16 {mt + ph / 2:.1f})">Vendas por m² →</text>')
    out.append(f'<text x="{ml + 8}" y="{mt + 14}" font-size="11.5" fill="{MUTED}">'
               f'tamanho da bolha = fluxo de visitantes</text>')
    if not destaque:
        # Degradação: sem loja de alto ticket, o gráfico diz que não há — não aponta para outra.
        out.append(f'<text x="{ml + 8}" y="{mt + 30}" font-size="11.5" fill="{MUTED}">'
                   f'nenhuma loja isola alto ticket e baixo tráfego nesta base</text>')
    out.append("</svg>")
    return "\n".join(out)


# ------------------------------------------------------------------ projeção mensal

def projecao_mensal(livro: Livro) -> str:
    """Observed against CH-2's seasonal model. The two lines nearly coincide — which is precisely
    what the assumption label above this chart exists to qualify."""
    linhas = sorted(livro.serie, key=lambda r: r["mes_num"])
    mult = {int(k): float(v) for k, v in livro.sazonal["multiplicadores_mes"].items()}
    base = mean(r["vendas_m2_media"] for r in linhas)

    obs = [r["vendas_m2_media"] for r in linhas]
    proj = [base * mult[int(r["mes_num"])] for r in linhas]
    rot = [str(r["mes_nome"])[:3] for r in linhas]

    W, H = 620, 340
    ml, mr, mt, mb = 64, 96, 18, 44
    pw, ph = W - ml - mr, H - mt - mb
    lo, hi = min(obs + proj) * 0.90, max(obs + proj) * 1.08

    def x(i: int) -> float:
        return ml + (i + 0.5) * (pw / 12)

    def y(v: float) -> float:
        return mt + ph - (v - lo) / (hi - lo) * ph

    out = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" '
        f'aria-label="Vendas por m² observadas contra o modelo sazonal, nos 12 meses. As duas '
        f'séries praticamente se sobrepõem." xmlns="http://www.w3.org/2000/svg">',
        f'<rect width="{W}" height="{H}" fill="{SURF}"/>',
    ]
    for i in range(4):
        gy = mt + ph * i / 3
        out.append(f'<line x1="{ml}" y1="{gy:.1f}" x2="{ml + pw}" y2="{gy:.1f}" stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<text x="{ml - 10}" y="{gy + 4:.1f}" text-anchor="end" font-size="11" fill="{MUTED}" '
                   f'style="font-variant-numeric:tabular-nums">{_fmt(hi - (hi - lo) * i / 3, 0)}</text>')

    # o modelo entra como faixa grossa por baixo; o observado por cima, fino — a sobreposição é o ponto
    d = " ".join(f"{'M' if i == 0 else 'L'}{x(i):.1f},{y(v):.1f}" for i, v in enumerate(proj))
    out.append(f'<path d="{d}" fill="none" stroke="{CINZA}" stroke-width="6" stroke-linejoin="round" '
               f'stroke-linecap="round" stroke-opacity="0.85"/>')
    d = " ".join(f"{'M' if i == 0 else 'L'}{x(i):.1f},{y(v):.1f}" for i, v in enumerate(obs))
    out.append(f'<path d="{d}" fill="none" stroke="{SERIE_1}" stroke-width="2" stroke-linejoin="round" '
               f'stroke-linecap="round"/>')

    for rotulo, valor, cor, dy in (("Modelo", proj[11], CINZA, -12), ("Observado", obs[11], SERIE_1, 14)):
        out.append(f'<circle cx="{ml + pw + 14}" cy="{y(valor) + dy:.1f}" r="4" fill="{cor}"/>')
        out.append(f'<text x="{ml + pw + 23}" y="{y(valor) + dy + 4.5:.1f}" font-size="12.5" '
                   f'font-weight="600" fill="{INK}">{rotulo}</text>')

    out.append(f'<line x1="{ml}" y1="{mt + ph}" x2="{ml + pw}" y2="{mt + ph}" stroke="{EIXO}" stroke-width="1"/>')
    for i, r in enumerate(rot):
        out.append(f'<text x="{x(i):.1f}" y="{mt + ph + 18}" text-anchor="middle" font-size="11" '
                   f'fill="{MUTED}">{escape(r)}</text>')
    out.append("</svg>")
    return "\n".join(out)


# ------------------------------------------------------------------ grade do cenário

def cenario_barras(livro: Livro) -> str:
    """CH-2's March scenario grid, in R$/m² — the unit that survives without the area assumption."""
    grade = livro.insights["cenario_marco"]["grade"]
    lifts = [float(g["lift_fluxo_pct"]) for g in grade]
    ganhos = [float(g["ganho_r$_por_m2"]) for g in grade]

    W, H = 430, 340
    ml, mr, mt, mb = 16, 16, 32, 58
    pw, ph = W - ml - mr, H - mt - mb
    topo = max(ganhos) * 1.20

    def y(v: float) -> float:
        return mt + ph - v / topo * ph

    out = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" '
        f'aria-label="Ganho em reais por metro quadrado em março conforme o aumento de fluxo que a '
        f'campanha entregar." xmlns="http://www.w3.org/2000/svg">',
        f'<rect width="{W}" height="{H}" fill="{SURF}"/>',
    ]
    n = len(grade)
    bw = pw / n - 18
    for i, (lift, ganho) in enumerate(zip(lifts, ganhos)):
        bx = ml + i * (pw / n) + 9
        destaque = abs(lift - 10.0) < 1e-9   # a linha que a recomendação cita
        cor = SERIE_2 if destaque else CINZA
        out.append(
            f'<path d="M{bx:.1f},{mt + ph:.1f} L{bx:.1f},{y(ganho) + 4:.1f} '
            f'Q{bx:.1f},{y(ganho):.1f} {bx + 4:.1f},{y(ganho):.1f} '
            f'L{bx + bw - 4:.1f},{y(ganho):.1f} Q{bx + bw:.1f},{y(ganho):.1f} {bx + bw:.1f},{y(ganho) + 4:.1f} '
            f'L{bx + bw:.1f},{mt + ph:.1f} Z" fill="{cor}"/>'
        )
        out.append(f'<text x="{bx + bw / 2:.1f}" y="{y(ganho) - 9:.1f}" text-anchor="middle" font-size="13" '
                   f'font-weight="700" fill="{INK}" style="font-variant-numeric:tabular-nums">'
                   f'{_fmt(ganho, 0)}</text>')
        out.append(f'<text x="{bx + bw / 2:.1f}" y="{mt + ph + 20:.1f}" text-anchor="middle" font-size="12" '
                   f'font-weight="{700 if destaque else 400}" fill="{INK if destaque else MUTED}">'
                   f'+{_fmt(lift, 0)}%</text>')

    out.append(f'<line x1="{ml}" y1="{mt + ph}" x2="{ml + pw}" y2="{mt + ph}" stroke="{EIXO}" stroke-width="1"/>')
    out.append(f'<text x="{ml}" y="18" font-size="12" fill="{INK_2}">ganho em R$/m² no mês</text>')
    out.append(f'<text x="{ml + pw / 2:.1f}" y="{H - 12}" text-anchor="middle" font-size="12" fill="{INK_2}">'
               f'aumento de fluxo que a campanha precisa entregar</text>')
    out.append("</svg>")
    return "\n".join(out)
