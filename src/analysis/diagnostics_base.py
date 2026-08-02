"""Constantes e helpers compartilhados dos diagnósticos (CH-2).

Os cortes (VIF 10, GVIF ajustado √10, condição 30) e o arredondamento moram num
lugar só — dois módulos com cortes próprios seriam dois vereditos para a mesma
premissa. Extraído de `diagnostics.py` sem mudança de comportamento.
"""

from __future__ import annotations

import numpy as np


ALFA = 0.05

# Conventional cut-offs, named once so every reading quotes the same number.
CORTE_VIF = 10.0
CORTE_GVIF_AJUSTADO = np.sqrt(CORTE_VIF)   # GVIF^(1/2df) is on the sqrt(VIF) scale
CORTE_CONDICAO = 30.0                      # Belsley-Kuh-Welsch


def _p(valor: float) -> float:
    return round(float(valor), 6)


def _r(valor: float, casas: int = 4) -> float:
    return round(float(valor), casas)


def _veredito(p_valor: float, alfa: float = ALFA) -> str:
    return "rejeita H0" if p_valor < alfa else "não rejeita H0"
