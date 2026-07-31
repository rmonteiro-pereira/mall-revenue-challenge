"""pt-BR number formatting for evaluator-facing deliverables.

Deliverables are written in pt-BR, so numbers use "." for thousands and "," for decimals. This is
deliberately independent of the machine locale: the same repo has to render the same strings on a
pt-BR laptop and on an en-US CI runner.
"""

from __future__ import annotations

MINUS = "−"  # true minus sign, not a hyphen — renders correctly next to digits


def num(value: float, casas: int = 2) -> str:
    """1422.38 -> '1.422,38'."""
    negative = value < 0
    text = f"{abs(value):,.{casas}f}"
    # en-US grouping -> pt-BR grouping, via a placeholder so the swap cannot collide
    text = text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    return (MINUS + text) if negative else text


def pct(value: float, casas: int = 1) -> str:
    """0.171 -> '17,1%'. Takes a fraction, not an already-multiplied percentage."""
    return num(value * 100, casas) + "%"


def pct_pts(value: float, casas: int = 2) -> str:
    """Already-in-percent value: 8.5 -> '8,50%'."""
    return num(value, casas) + "%"


def delta_pct(value: float, casas: int = 1) -> str:
    """Signed change from a fraction: -0.171 -> '−17,1%', 0.349 -> '+34,9%'."""
    body = num(abs(value) * 100, casas)
    return (MINUS if value < 0 else "+") + body + "%"


def brl(value: float, casas: int = 2) -> str:
    return "R$ " + num(value, casas)


def brl_compact(value: float) -> str:
    """Large money in a form a director reads at a glance: 'R$ 1,2 mi'."""
    if abs(value) >= 1_000_000:
        return "R$ " + num(value / 1_000_000, 2) + " mi"
    if abs(value) >= 1_000:
        return "R$ " + num(value / 1_000, 1) + " mil"
    return brl(value)


def ratio(value: float, casas: int = 3) -> str:
    """Correlations, elasticities, R^2 — no unit, no percent."""
    return num(value, casas)


def interval(low: float, high: float, casas: int = 2) -> str:
    return f"[{num(low, casas)}; {num(high, casas)}]"
