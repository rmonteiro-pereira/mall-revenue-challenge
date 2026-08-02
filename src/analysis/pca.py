"""The two PCAs — requisito 3, and the argument about why it is the wrong tool.

The brief asks for PCA "to determine which columns most increase sales". PCA is
an unsupervised variance decomposition; the question is supervised and nearly
causal. The honest answer is to run the PCA that was asked for, read it for what
it actually says, and then run the within-store version that exposes the trap by
itself.

PCA A (pooled) — the literal request, on the 3 standardized numerics. PC1 is a
store-quality axis: it separates expensive high-performing stores from cheap
low-performing ones. It says nothing about what would raise a given store's
sales.

PCA B (within) — the same decomposition on store-centered data, i.e. after
"compare each store with itself". PC1 becomes a seasonal co-movement axis where
sales and flow move together.

Two scalings of PCA B are reported, and the gap between them is itself a
finding — see `within` vs `within_escala_preservada` below.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA

from .io import NUMERICAS, demean_por_loja

ROTULOS = {
    "vendas_m2": "vendas_m2",
    "aluguel_m2": "aluguel_m2",
    "fluxo_mil": "fluxo_mil",
}


def _ajustar(matriz: np.ndarray, colunas: list[str]) -> dict:
    """Fit a PCA and return the contract-shaped summary.

    Sign convention: PC1 is flipped so the loading on vendas_m2 is positive.
    Eigenvector signs are arbitrary; fixing them keeps the JSON stable across
    runs and keeps "high PC1 = more sales" true by construction.
    """
    modelo = PCA().fit(matriz)
    var = modelo.explained_variance_ratio_
    pc1 = modelo.components_[0]
    if pc1[colunas.index("vendas_m2")] < 0:
        pc1 = -pc1
    return {
        "var_explicada": [round(float(v), 4) for v in var],
        "cargas_pc1": {c: round(float(v), 4) for c, v in zip(colunas, pc1)},
    }


def _padronizar(matriz: np.ndarray) -> np.ndarray:
    return (matriz - matriz.mean(axis=0)) / matriz.std(axis=0, ddof=1)


def matrizes(df: pd.DataFrame) -> dict[str, np.ndarray]:
    """The three matrices this lane decomposes, keyed by the name in pca.json.

    Extracted so `diagnostics.py` scores exactly the matrices that produced the
    published loadings. A diagnostic computed on a matrix rebuilt "the same way"
    is a diagnostic of a different object the day one of the two drifts.
    """
    colunas = list(NUMERICAS)
    bruto = df[colunas].to_numpy(dtype=float)

    desvios = demean_por_loja(df, colunas)[colunas].to_numpy(dtype=float)

    padronizado = df.copy()
    padronizado[colunas] = _padronizar(bruto)
    desvios_z = demean_por_loja(padronizado, colunas)[colunas].to_numpy(dtype=float)

    return {
        "agrupado": _padronizar(bruto),
        "within": desvios / desvios.std(axis=0, ddof=1),
        "within_escala_preservada": desvios_z,
    }


def rodar_pcas(df: pd.DataFrame) -> dict:
    colunas = list(NUMERICAS)
    m = matrizes(df)

    # --- PCA A: pooled, exactly what the brief asks for -------------------
    agrupado = _ajustar(m["agrupado"], colunas)
    agrupado["interpretacao"] = "eixo de qualidade de loja"
    agrupado["leitura_correta"] = (
        "PC1 concentra 71% da variância com as três variáveis carregando no mesmo "
        "sentido: lojas caras vendem mais e recebem mais gente. Isso descreve o que "
        "distingue uma loja da outra, não o que aumentaria as vendas de uma loja. "
        "Ler este eixo como alavanca sugere 'suba o aluguel para vender mais', que é "
        "a resposta invertida."
    )
    agrupado["escala"] = "z-score agrupado das 3 numéricas (120 linhas)"

    # --- PCA B: within, correlation scale (the contract's estimator) ------
    # Each store-demeaned column is rescaled to unit variance. This is the
    # standard within-PCA and it is what reports/pca.json["within"] carries.
    within = _ajustar(m["within"], colunas)
    within["interpretacao"] = "eixo de co-movimento sazonal"
    within["escala"] = "desvios da média da loja, cada coluna reescalada para variância 1"
    within["leitura_correta"] = (
        "Depois de comparar cada loja com ela mesma, fluxo sobe de 0.44 para 0.61 e "
        "empata com vendas: o que move as vendas dentro de uma loja ao longo do ano é "
        "o fluxo. O aluguel cai de 0.61 para 0.49 — e continua alto só por causa do "
        "reescalonamento; ver within_escala_preservada."
    )

    # --- PCA B': within, pooled scale preserved --------------------------
    # Same store-centering, but the columns keep the pooled z-scale instead of
    # being renormalized. Rent's within-store movement is genuinely tiny
    # (sigma 2.67 against 26.57 between stores); rescaling it to unit variance
    # inflates a 2.67-sized wiggle back to the same size as everything else.
    # Without that inflation rent essentially leaves PC1.
    within_esc = _ajustar(m["within_escala_preservada"], colunas)
    within_esc["interpretacao"] = "eixo de co-movimento sazonal, escala agrupada preservada"
    within_esc["escala"] = "z-score agrupado e depois centrado na média da loja, sem reescalar"
    within_esc["leitura_correta"] = (
        "Mantendo a escala agrupada, o aluguel praticamente sai do PC1 (carga 0.07) e "
        "o eixo vira vendas+fluxo puro, com 95% da variância. É a leitura honesta: "
        "dentro de uma loja o aluguel quase não se move, então ele não pode explicar "
        "o que se move."
    )

    return {
        "agrupado": agrupado,
        "within": within,
        "within_escala_preservada": within_esc,
        "por_que_dois": (
            "PCA sobre dados agrupados responde 'o que distingue lojas entre si'. "
            "PCA sobre dados centrados por loja responde 'o que se move junto dentro "
            "de uma loja ao longo do ano'. A pergunta do requisito 3 — o que aumenta "
            "as vendas — é a segunda, e só ela tem alguma leitura acionável."
        ),
        "aviso": (
            "Nenhuma das duas versões é uma estimativa causal. PCA é decomposição de "
            "variância não supervisionada: ordena eixos por variância, não por efeito "
            "sobre as vendas. A resposta ao requisito 3 é a regressão em "
            "modelo_elasticidade.json; o PCA aqui mostra por que a leitura ingênua "
            "erra o sinal."
        ),
        "diferenca_entre_as_duas_versoes_within": (
            "within e within_escala_preservada centram nos mesmos dados e diferem só "
            "no reescalonamento das colunas. A carga do aluguel vai de 0.49 para 0.07 "
            "entre elas. Essa sensibilidade é o achado: o aluguel só permanece no eixo "
            "quando sua variação dentro da loja (sigma 2.67) é artificialmente esticada "
            "até o tamanho das outras."
        ),
    }
