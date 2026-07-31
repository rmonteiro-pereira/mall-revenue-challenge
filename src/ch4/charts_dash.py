"""Charts that only the web dashboard uses.

Same rules as `charts.py`: every coordinate is scaled from a file, and colours come out as CSS
custom properties so the page's theme decides how they render.
"""

from __future__ import annotations

from html import escape

from .charts import CINZA, EIXO, GRID, INK, INK_2, MUTED, SERIE_1, SERIE_2, SURF, _fmt
from .facts import Livro, mean


# ------------------------------------------------------------------ dispersão entre lojas

def dispersao_lojas(livro: Livro) -> str:
    """Ten stores, rent/m² against sales/m². The rising cloud is exactly what produces the pooled
    r — and Joias Elegance, top-right with the smallest bubble, is why it misleads."""
    lojas = sorted(livro.dim, key=lambda r: r["aluguel_m2_medio"])
    xs = [r["aluguel_m2_medio"] for r in lojas]
    ys = [r["vendas_m2_media"] for r in lojas]
    fs = [r["fluxo_mil_medio"] for r in lojas]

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

    out = [
        f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" '
        f'aria-label="Dispersão das 10 lojas: aluguel por m² na horizontal, vendas por m² na '
        f'vertical, tamanho da bolha pelo fluxo de visitantes. Joias Elegance aparece no alto à '
        f'direita com a menor bolha de todas." xmlns="http://www.w3.org/2000/svg">',
        f'<rect width="{W}" height="{H}" fill="{SURF}"/>',
    ]
    for i in range(5):
        gy = mt + ph * i / 4
        out.append(f'<line x1="{ml}" y1="{gy:.1f}" x2="{ml + pw}" y2="{gy:.1f}" stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<text x="{ml - 10}" y="{gy + 4:.1f}" text-anchor="end" font-size="11" fill="{MUTED}" '
                   f'style="font-variant-numeric:tabular-nums">{_fmt(y1 - (y1 - y0) * i / 4, 0)}</text>')

    for loja, x, y, f in zip([r["loja"] for r in lojas], xs, ys, fs):
        joias = loja == "Joias Elegance"
        out.append(f'<circle cx="{px(x):.1f}" cy="{py(y):.1f}" r="{raio(f):.1f}" '
                   f'fill="{SERIE_2 if joias else SERIE_1}" fill-opacity="{0.95 if joias else 0.5}" '
                   f'stroke="{SURF}" stroke-width="2"/>')
        if joias:
            out.append(f'<text x="{px(x) - 14:.1f}" y="{py(y) - raio(f) - 9:.1f}" text-anchor="end" '
                       f'font-size="12.5" font-weight="700" fill="{INK}">Joias Elegance</text>')

    out.append(f'<line x1="{ml}" y1="{mt + ph}" x2="{ml + pw}" y2="{mt + ph}" stroke="{EIXO}" stroke-width="1"/>')
    out.append(f'<text x="{ml + pw / 2:.1f}" y="{H - 10}" text-anchor="middle" font-size="12" fill="{INK_2}">'
               f'Aluguel por m² — média da loja →</text>')
    out.append(f'<text x="16" y="{mt + ph / 2:.1f}" font-size="12" fill="{INK_2}" text-anchor="middle" '
               f'transform="rotate(-90 16 {mt + ph / 2:.1f})">Vendas por m² →</text>')
    out.append(f'<text x="{ml + 8}" y="{mt + 14}" font-size="11.5" fill="{MUTED}">'
               f'tamanho da bolha = fluxo de visitantes</text>')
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
