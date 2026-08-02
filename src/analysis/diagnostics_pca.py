"""Adequação da PCA (F): scree, Kaiser, comunalidades, KMO, Bartlett, cond(R).

Pontua as matrizes que `pca.matrizes` expõe — a extração daquela função existiu
para este módulo poder medi-la. Extraído de `diagnostics.py` (CH-2) sem mudança
de comportamento.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as sps
from .io import NUMERICAS
from .pca import matrizes as matrizes_pca
from .diagnostics_base import _p, _r, _veredito



# --------------------------------------------------------------------------- F


def _kmo(r: np.ndarray) -> tuple[float, np.ndarray]:
    """Kaiser-Meyer-Olkin sampling adequacy, overall and per variable.

    KMO = Σ r² / (Σ r² + Σ p²) off the diagonal, where p is the partial
    correlation. It answers "is there enough shared variance for a common-factor
    reduction to mean anything", which with 3 variables is a fair question to ask
    and a fair one to answer badly.
    """
    inversa = np.linalg.inv(r)
    d = np.sqrt(np.diag(inversa))
    parcial = -inversa / np.outer(d, d)
    fora = ~np.eye(r.shape[0], dtype=bool)
    soma_r = float((r[fora] ** 2).sum())
    soma_p = float((parcial[fora] ** 2).sum())
    geral = soma_r / (soma_r + soma_p)

    por_variavel = np.empty(r.shape[0])
    for i in range(r.shape[0]):
        outros = [k for k in range(r.shape[0]) if k != i]
        sr = float((r[i, outros] ** 2).sum())
        sp = float((parcial[i, outros] ** 2).sum())
        por_variavel[i] = sr / (sr + sp)
    return geral, por_variavel


def _bartlett_esfericidade(r: np.ndarray, n: int) -> dict:
    p = r.shape[0]
    sinal, log_det = np.linalg.slogdet(r)
    qui2 = -((n - 1) - (2 * p + 5) / 6.0) * log_det
    gl = p * (p - 1) / 2
    return {
        "qui_quadrado": _r(float(qui2), 2),
        "graus_de_liberdade": int(gl),
        "p_valor": _p(float(sps.chi2.sf(qui2, gl))),
        "n_usado": int(n),
        "determinante_da_correlacao": _r(float(sinal * np.exp(log_det)), 6),
        "veredito": _veredito(float(sps.chi2.sf(qui2, gl))),
    }


def _rotulo_kmo(valor: float) -> str:
    if valor >= 0.80:
        return "meritório"
    if valor >= 0.70:
        return "mediano"
    if valor >= 0.60:
        return "medíocre"
    if valor >= 0.50:
        return "ruim"
    return "inaceitável"


def _diagnostico_de_uma_pca(matriz: np.ndarray, colunas: list[str], n_efetivo: int) -> dict:
    """Scree, Kaiser, communalities, KMO, Bartlett and cond(R) for one scale."""
    centrada = matriz - matriz.mean(axis=0)
    cov = np.cov(centrada, rowvar=False, ddof=1)
    autovalores_cov = np.linalg.eigvalsh(cov)[::-1]

    r = np.corrcoef(matriz, rowvar=False)
    autovalores_r, autovetores_r = np.linalg.eigh(r)
    ordem = np.argsort(autovalores_r)[::-1]
    autovalores_r = autovalores_r[ordem]
    autovetores_r = autovetores_r[:, ordem]

    # Structure loadings on the correlation scale: eigenvector × sqrt(eigenvalue).
    cargas = autovetores_r * np.sqrt(np.clip(autovalores_r, 0, None))
    comunalidades = {
        f"k={k}": {
            c: _r(float((cargas[i, :k] ** 2).sum())) for i, c in enumerate(colunas)
        }
        for k in (1, 2)
    }

    kaiser = int((autovalores_r > 1.0).sum())
    kmo_geral, kmo_var = _kmo(r)

    return {
        "autovalores_da_correlacao": [_r(float(v)) for v in autovalores_r],
        "autovalores_da_covariancia": [_r(float(v)) for v in autovalores_cov],
        "scree_var_explicada": [
            _r(float(v / autovalores_cov.sum())) for v in autovalores_cov
        ],
        "kaiser_n_componentes": kaiser,
        "kaiser_nota": (
            "número de autovalores da MATRIZ DE CORRELAÇÃO acima de 1. O critério só "
            "faz sentido nessa matriz: em escala de covariância, 1 não é referência "
            "de nada."
        ),
        "comunalidades": comunalidades,
        "comunalidades_nota": (
            "soma dos quadrados das cargas de estrutura (autovetor × √autovalor) nos "
            "k primeiros componentes. k=1 é o eixo que o projeto publica; k=2 mostra "
            "quanto de cada variável o PC1 sozinho deixa de fora."
        ),
        "kmo_geral": _r(float(kmo_geral)),
        "kmo_rotulo": _rotulo_kmo(float(kmo_geral)),
        "kmo_por_variavel": {c: _r(float(kmo_var[i])) for i, c in enumerate(colunas)},
        "bartlett_esfericidade": _bartlett_esfericidade(r, n_efetivo),
        "numero_de_condicao_da_correlacao": _r(
            float(autovalores_r[0] / autovalores_r[-1]), 2
        ),
        "numero_de_condicao_nota": (
            "razão entre o maior e o menor autovalor da matriz de correlação. Acima de "
            "~30 indica que uma direção do espaço é quase degenerada."
        ),
    }


def diagnosticos_pca(df: pd.DataFrame) -> dict:
    colunas = list(NUMERICAS)
    mats = matrizes_pca(df)
    n = len(df)
    n_lojas = int(df["loja"].nunique())

    # Store-centering costs one degree of freedom per store. Bartlett's chi2 is
    # a function of n; feeding it 120 for a matrix that only has 110 independent
    # rows overstates the statistic.
    n_efetivo = {
        "agrupado": n,
        "within": n - n_lojas,
        "within_escala_preservada": n - n_lojas,
    }

    blocos = {
        nome: _diagnostico_de_uma_pca(mat, colunas, n_efetivo[nome])
        for nome, mat in mats.items()
    }

    kmo_agr = blocos["agrupado"]["kmo_geral"]
    kmo_wit = blocos["within"]["kmo_geral"]
    p_bar = blocos["agrupado"]["bartlett_esfericidade"]["p_valor"]

    return {
        "pergunta": "o PCA é adequado a esta base? e quantos eixos ele realmente sustenta?",
        "n_variaveis": len(colunas),
        "n_observacoes": n,
        "n_efetivo_por_escala": n_efetivo,
        "n_efetivo_nota": (
            f"as duas escalas within centram na média de cada uma das {n_lojas} lojas, "
            f"o que consome {n_lojas} graus de liberdade: o Bartlett delas usa "
            f"{n - n_lojas}, não {n}. Usar {n} inflaria o qui-quadrado."
        ),
        **blocos,
        "por_que_within_e_within_escala_preservada_coincidem": (
            "KMO, Bartlett, autovalores da correlação e critério de Kaiser são "
            "IDÊNTICOS entre `within` e `within_escala_preservada`, e isso não é bug: "
            "as duas matrizes diferem só por um reescalonamento de colunas, e a matriz "
            "de correlação é invariante a isso. O que difere entre elas é a decomposição "
            "da COVARIÂNCIA — que é justamente onde a carga do aluguel desaba de 0,49 "
            "para 0,07. Ou seja, a diferença que o projeto publica como achado é "
            "estritamente um efeito de escala, e estes diagnósticos provam isso em vez "
            "de afirmá-lo."
        ),
        "leitura": (
            f"**KMO é o achado desconfortável e ele fica.** Com apenas {len(colunas)} "
            f"variáveis, a adequação amostral marca {kmo_agr:.3f} na escala agrupada "
            f"({_rotulo_kmo(kmo_agr)}) e {kmo_wit:.3f} na within "
            f"({_rotulo_kmo(kmo_wit)}). "
            + (
                "Abaixo de 0,50 Kaiser classifica como inaceitável para redução por "
                "fatores comuns. "
                if min(kmo_agr, kmo_wit) < 0.50
                else "Abaixo de 0,60 a literatura chama de medíocre. "
                if min(kmo_agr, kmo_wit) < 0.60
                else ""
            )
            + f"Bartlett rejeita esfericidade (p={p_bar:.5f}), ou seja há correlação a "
            "decompor — mas Bartlett é fácil de rejeitar e diz apenas que a matriz não é "
            "a identidade. **A leitura honesta: com 3 variáveis o PCA aqui é descrição "
            "geométrica de uma nuvem, não redução de dimensionalidade com garantia "
            "amostral.** Isso não invalida nada do que o projeto conclui pelo PCA, "
            "porque o que ele conclui é negativo — 'o PC1 agrupado é eixo de qualidade "
            "de loja, logo não é alavanca' — e para essa leitura bastam as cargas. Mas "
            "quem quisesse usar o PC1 como escore construído, índice ou insumo de um "
            "modelo a jusante teria aqui o motivo para não fazer isso. A resposta ao "
            "requisito 3 continua sendo a regressão, e este bloco reforça essa escolha "
            "em vez de enfraquecê-la."
        ),
        "ressalva_amostral": (
            "Bartlett com n=120 rejeita praticamente qualquer correlação não nula; o "
            "p-valor dele não é evidência de que o PCA seja uma boa ideia. O KMO não "
            "tem distribuição amostral e não vem com p-valor: é regra de bolso, e com "
            "3 variáveis o denominador tem 3 correlações parciais só — pouca coisa para "
            "sustentar um índice. Ambos são reportados com essa fragilidade dita, não "
            "escondida."
        ),
    }
