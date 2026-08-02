"""A decomposição analítica exata do linear — e a identidade que a torna honesta.

Para f(x)=β₀+Σβᵢxᵢ, φᵢ(x)=βᵢ(xᵢ−E[xᵢ]) em forma fechada. A identidade
média|φᵢ| = |βᵢ|·E|xᵢ − x̄ᵢ| é MEDIDA aqui (`decomposicao_analitica`) e é o
argumento de que SHAP é ornamental nesta base — o bloco `onde_shap_e_ornamental`
de `shapley.analisar` publica o resultado. Extraído de `shapley.py` (CH-2) sem
mudança de comportamento.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from .shapley_base import _ROTULO_DE_TERMO



def _bloco_do_regressor(nome: str) -> str:
    for prefixo, rotulo in _ROTULO_DE_TERMO.items():
        if nome.startswith(prefixo):
            return rotulo
    return nome


def decomposicao_analitica(fit) -> dict:
    """`φᵢ = βᵢ(xᵢ − E[xᵢ])`, em forma fechada, sobre um ajuste do statsmodels.

    Os regressores de um mesmo termo categórico são somados num bloco só. A soma
    é **livre de base**: trocar a loja de referência muda os βs e o intercepto,
    mas `Σ_d β_d (x_d − x̄_d) = g(nível) − E[g]` não muda. É a mesma propriedade
    que `models.modelo_sazonal` já compra lendo os efeitos de uma grade de
    previsão — nenhuma loja de referência arbitrária vaza para o JSON.
    """
    X = np.asarray(fit.model.exog, dtype=float)
    nomes = list(fit.model.exog_names)
    beta = np.asarray(fit.params, dtype=float)
    phi = (X - X.mean(axis=0)) * beta          # (n, p); a coluna do intercepto dá zero

    blocos: dict[str, np.ndarray] = {}
    for j, nome in enumerate(nomes):
        if nome == "Intercept":
            continue
        rotulo = _bloco_do_regressor(nome)
        blocos[rotulo] = blocos.get(rotulo, np.zeros(len(X))) + phi[:, j]

    ajustado = np.asarray(fit.fittedvalues, dtype=float)
    soma = np.sum(list(blocos.values()), axis=0)
    erro_aditividade = float(np.max(np.abs(ajustado - (ajustado.mean() + soma))))

    # A identidade que torna SHAP redundante no linear: para um regressor
    # contínuo, média|φ| é exatamente |β| vezes o desvio absoluto médio de x.
    identidade = {}
    for j, nome in enumerate(nomes):
        if nome == "Intercept" or _bloco_do_regressor(nome) != nome:
            continue
        desvio = float(np.abs(X[:, j] - X[:, j].mean()).mean())
        esperado = abs(beta[j]) * desvio
        identidade[nome] = {
            "beta": round(float(beta[j]), 6),
            "desvio_absoluto_medio_do_x": round(desvio, 6),
            "media_abs_phi": round(float(np.abs(phi[:, j]).mean()), 6),
            "beta_vezes_desvio": round(esperado, 6),
            "diferenca": float(abs(np.abs(phi[:, j]).mean() - esperado)),
        }

    return {
        "formula": fit.model.formula,
        "forma_fechada": "phi_i(x) = beta_i * (x_i - media(x_i))",
        "media_abs_phi_por_bloco": {
            k: round(float(np.abs(v).mean()), 6) for k, v in blocos.items()
        },
        "desvio_padrao_phi_por_bloco": {
            k: round(float(np.std(v, ddof=1)), 6) for k, v in blocos.items()
        },
        "ordem_por_importancia": [
            k
            for k, _ in sorted(
                ((k, float(np.abs(v).mean())) for k, v in blocos.items()),
                key=lambda t: -t[1],
            )
        ],
        "valor_base_e_ajuste_medio": round(float(ajustado.mean()), 6),
        "erro_maximo_de_aditividade": erro_aditividade,
        "aditividade_nota": (
            "acurácia local (axioma de Lundberg): f(x) = E[f] + Σφ. O erro máximo "
            "acima é precisão de ponto flutuante, não aproximação — a decomposição "
            "do linear é exata por construção, não estimada."
        ),
        "identidade_com_a_tabela_de_coeficientes": identidade,
        "identidade_nota": (
            "média|φᵢ| = |βᵢ|·E|xᵢ − x̄ᵢ|. A 'importância SHAP' de um regressor "
            "contínuo no linear é o coeficiente vezes a dispersão do regressor — o "
            "coeficiente padronizado, com outro nome. Diferença medida: zero."
        ),
        "phi": blocos,
    }


def exemplo_local(df: pd.DataFrame, fit, decomposicao: dict) -> dict:
    """Onde φ NÃO é ornamental nem no linear: explicar UMA observação.

    A tabela de coeficientes responde "quanto vale o fluxo em média"; φ responde
    "por que ESTA loja neste mês ficou onde ficou", e responde com uma soma que
    fecha na previsão. É a forma que a CH-3 consegue narrar sem inventar.
    """
    posicional = int(np.argmax(df["vendas_m2"].to_numpy(dtype=float)))
    linha = df.iloc[posicional]
    partes = {k: float(v[posicional]) for k, v in decomposicao["phi"].items()}
    base = decomposicao["valor_base_e_ajuste_medio"]
    return {
        "observacao": {
            "loja": str(linha["loja"]),
            "mes_num": int(linha["mes_num"]),
            "evento": str(linha["evento"]),
            "vendas_m2": round(float(linha["vendas_m2"]), 2),
        },
        "valor_base_log": round(base, 6),
        "contribuicoes_log": {k: round(v, 6) for k, v in partes.items()},
        "contribuicoes_multiplicativas": {
            k: round(float(np.exp(v)), 4) for k, v in partes.items()
        },
        "soma_log": round(float(base + sum(partes.values())), 6),
        "ajustado_log": round(
            float(np.asarray(fit.fittedvalues, dtype=float)[posicional]), 6
        ),
        "leitura": (
            f"{linha['loja']} em {linha['evento']}: a decomposição da linha fecha na "
            "previsão — "
            + " × ".join(f"{np.exp(v):.3f} ({k})" for k, v in partes.items())
            + f" sobre a base de {np.exp(base):.1f} R$/m². Este é o uso de SHAP que a "
            "tabela de coeficientes NÃO cobre: ela dá o efeito médio, não a conta desta "
            "observação."
        ),
    }
