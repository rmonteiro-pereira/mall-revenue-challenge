"""A arena compartilhada da seção de Shapley: dados, GBM e constantes.

Os hiperparâmetros são os MESMOS de `validation.py` — a pergunta é sobre aquele
boosting, e trocar a configuração aqui responderia sobre outro modelo. Extraído
de `shapley.py` (CH-2) sem mudança de comportamento; a fachada continua lá.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor


FEATURES = ("loja_ordem", "mes_num", "log_fluxo")

# Os mesmos hiperparâmetros do GBM de `validation.py`. A pergunta é sobre AQUELE
# boosting; trocar a configuração aqui responderia sobre outro modelo.
GBM_KWARGS = dict(n_estimators=300, learning_rate=0.05, max_depth=2, random_state=0)

SEED = 0
N_BOOTSTRAP = 120
N_SEMENTES = 20
N_PLACEBO = 5
PROFUNDIDADES = (1, 2, 3)
# 5 dobras, não 10. Com 120 linhas a diferença de viés entre 5 e 10 é pequena, e
# a grade de ablação é varrida duas vezes (uma na medição, outra na calibração de
# potência): 10 dobras dobrariam o custo do `run_all` para comprar um decimal que
# o intervalo de bootstrap engole.
N_FOLDS = 5

# Os dois braços da ablação varrem o MESMO orçamento de árvores, e o publicado é
# o melhor de cada um. Sem isso a ablação compara forma funcional E capacidade ao
# mesmo tempo: profundidade 2 não dá só interação, dá também mais capacidade por
# árvore, e o braço aditivo com 300 tocos ainda não convergiu. Medido nesta base:
# a maior parte do "ganho de interação" com orçamento igual era orçamento.
# A grade é simétrica de propósito — dar orçamento extra só ao aditivo trocaria o
# viés de lado em vez de removê-lo.
ORCAMENTOS = (300, 1200, 3600)
PROFUNDIDADES_KFOLD = (1, 2)

# Tamanho da interação PLANTADA na calibração de potência: a elasticidade passa a
# variar ±0.45 em torno da estimada, ou seja, de ~0,5 a ~1,4 entre a menor e a
# maior loja. É heterogeneidade grosseira de propósito — um detector que não
# acorda com isto não acorda com nada, e saber disso muda o que "não detectei"
# vale como evidência.
INTERACAO_PLANTADA = 0.45

# Abaixo disto a diferença de MAE é "empate" — o mesmo corte que
# `validation.veredito` usa para decidir GBM contra linear. Reaproveitado aqui
# para a ablação não inventar um critério próprio.
EMPATE_PP = 0.1


# ------------------------------------------------------------------------ arena

def arena(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, dict]:
    """Os três blocos da especificação saturada, na codificação que uma árvore usa.

    `loja_ordem` é a loja ordenada pela própria média anual de vendas/m², e não um
    índice arbitrário: uma árvore corta um inteiro por limiar, então numerar as
    lojas na ordem em que aparecem no CSV faria a partição significar "alfabeto".
    Ordenadas por tamanho, um corte em `loja_ordem` significa "lojas maiores
    contra menores", e `loja_ordem × log_fluxo` passa a ser exatamente a pergunta
    que o modelo condicional entregue supõe respondida: a elasticidade é a mesma
    em toda loja?
    """
    ordem = df.groupby("loja")["vendas_m2"].mean().sort_values()
    posicao = {loja: i for i, loja in enumerate(ordem.index)}
    X = np.column_stack(
        [
            df["loja"].map(posicao).to_numpy(dtype=float),
            df["mes_num"].to_numpy(dtype=float),
            df["log_fluxo"].to_numpy(dtype=float),
        ]
    )
    return X, df["log_vendas"].to_numpy(dtype=float), posicao


def com_fluxo_within(df: pd.DataFrame) -> pd.DataFrame:
    """A mesma base com `log_fluxo` medido contra a própria loja.

    Existe porque 63% da variância de log(fluxo) é ENTRE lojas nesta base: no
    nível, fluxo e identidade de loja são o mesmo regressor com dois nomes, e
    qualquer atribuição tem de repartir a informação comum entre os dois — o que
    aparece como "interação" sem que haja interação. Centrado dentro da loja, o
    fluxo vira sinal puramente within e a redundância some.
    """
    out = df.copy()
    out["log_fluxo"] = out.groupby("loja")["log_fluxo"].transform(lambda s: s - s.mean())
    return out


def _gbm(X: np.ndarray, y: np.ndarray, **kwargs) -> GradientBoostingRegressor:
    return GradientBoostingRegressor(**{**GBM_KWARGS, **kwargs}).fit(X, y)


# ----------------------------------------------- 1. decomposição analítica exata

_ROTULO_DE_TERMO = {"C(loja)": "efeito_fixo_loja", "C(mes_num)": "efeito_fixo_mes_evento"}
