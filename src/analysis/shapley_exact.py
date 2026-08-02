"""Shapley exato por enumeração de coalizões — model-agnostic e sem biblioteca.

Com 3 blocos de regressor são 8 coalizões: o valor de Shapley e o índice de
interação EXATOS cabem numa enumeração direta (é por isso que `shap` foi
avaliado e recusado — ver pyproject). Extraído de `shapley.py` (CH-2) sem
mudança de comportamento.
"""

from __future__ import annotations

import itertools
from math import factorial
import numpy as np



# ------------------------------------------------------------------ Shapley exato

def _pesos_shapley(k: int) -> dict[int, float]:
    return {s: factorial(s) * factorial(k - s - 1) / factorial(k) for s in range(k)}


def _pesos_interacao(k: int) -> dict[int, float]:
    return {
        s: factorial(s) * factorial(k - s - 2) / (2 * factorial(k - 1))
        for s in range(k - 1)
    }


def valores_de_coalizao(predict, X_fg: np.ndarray, X_bg: np.ndarray) -> dict:
    """`v(S)` para todo subconjunto S de regressores, esperança intervencional.

    `v(S)(x) = E_b[f(x_S, b_{S̄})]` — a média sobre o fundo (`background`) de
    prever com os regressores de S fixados em x e os demais tomados de uma
    observação do fundo. É a convenção `interventional` do SHAP, e é a que tem
    interpretação causal-no-modelo: "o que o modelo prevê se eu IMPUSER x_S".

    O preço está no docstring do módulo: com fluxo e mês quase colineares nesta
    base, parte das combinações (x_S, b_S̄) não existe no mundo — dezembro com
    fluxo de janeiro. O modelo é avaliado ali mesmo assim. Por isso o placebo e a
    ablação de profundidade existem ao lado: um mede o quanto disso é artefato do
    procedimento, o outro responde sem sair do suporte dos dados.
    """
    n_fg, k = X_fg.shape
    n_bg = X_bg.shape[0]
    fundo = np.tile(X_bg, (n_fg, 1))
    frente = np.repeat(X_fg, n_bg, axis=0)

    v: dict[tuple[int, ...], np.ndarray] = {}
    for r in range(k + 1):
        for S in itertools.combinations(range(k), r):
            Z = fundo.copy()
            for j in S:
                Z[:, j] = frente[:, j]
            v[S] = np.asarray(predict(Z), dtype=float).reshape(n_fg, n_bg).mean(axis=1)
    return v


def _phi_de_v(v: dict, forma: tuple[int, int]) -> np.ndarray:
    n, k = forma
    w = _pesos_shapley(k)
    phi = np.zeros((n, k), dtype=float)
    for i in range(k):
        outros = [j for j in range(k) if j != i]
        for r in range(k):
            for S in itertools.combinations(outros, r):
                phi[:, i] += w[len(S)] * (v[tuple(sorted(S + (i,)))] - v[S])
    return phi


def valores_shapley(predict, X_fg: np.ndarray, X_bg: np.ndarray) -> np.ndarray:
    """φ exato por enumeração de coalizões — `(n_fg, k)`."""
    return _phi_de_v(valores_de_coalizao(predict, X_fg, X_bg), X_fg.shape)


def interacoes_shapley(
    predict, X_fg: np.ndarray, X_bg: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """`(φ, Φ)` — valores de Shapley e a matriz de interação, ambos exatos.

    `Φ[:, i, j]` com i≠j é o índice de interação de Shapley; a diagonal recebe
    `φ_i − Σ_{j≠i} Φ_ij`, de modo que `ΣΦ = Σφ = f(x) − E[f]`. É a convenção de
    `shap.TreeExplainer(...).shap_interaction_values`, aqui obtida pela definição
    em vez de por TreeSHAP: com k=3 são 8 coalizões, e o exato cabe.
    """
    n, k = X_fg.shape
    v = valores_de_coalizao(predict, X_fg, X_bg)
    phi = _phi_de_v(v, (n, k))

    w2 = _pesos_interacao(k)
    Phi = np.zeros((n, k, k), dtype=float)
    for i, j in itertools.combinations(range(k), 2):
        restantes = [m for m in range(k) if m not in (i, j)]
        acc = np.zeros(n, dtype=float)
        for r in range(k - 1):
            for S in itertools.combinations(restantes, r):
                acc += w2[len(S)] * (
                    v[tuple(sorted(S + (i, j)))]
                    - v[tuple(sorted(S + (i,)))]
                    - v[tuple(sorted(S + (j,)))]
                    + v[S]
                )
        Phi[:, i, j] = acc
        Phi[:, j, i] = acc
    for i in range(k):
        Phi[:, i, i] = phi[:, i] - (Phi[:, i, :].sum(axis=1) - Phi[:, i, i])
    return phi, Phi


def share_de_interacao(Phi: np.ndarray) -> float:
    """Fração da atribuição média que vive fora da diagonal.

    0 = modelo puramente aditivo. É a resposta numérica à frase que
    `validacao.json` publicava em prosa — e ela só significa alguma coisa
    comparada ao mesmo número sobre dados sem interação (o placebo).
    """
    m = np.abs(Phi).mean(axis=0)
    total = m.sum()
    return float((total - np.trace(m)) / total) if total > 0 else 0.0


def _pares_de_interacao(Phi: np.ndarray) -> dict:
    # Import tardio: FEATURES é da arena (shapley.py), e importá-la no topo
    # criaria ciclo com o orquestrador, que importa este motor.
    from .shapley import FEATURES

    m = np.abs(Phi).mean(axis=0)
    total = m.sum()
    return {
        f"{FEATURES[i]}_x_{FEATURES[j]}": round(float(2 * m[i, j] / total), 6)
        for i, j in itertools.combinations(range(len(FEATURES)), 2)
    }
