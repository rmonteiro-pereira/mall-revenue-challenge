"""Influência e alavancagem (E): Cook, hat, DFBETAS e as reestimativas.

O único bloco que REFITA o modelo — sem as marcadas por Cook e deixando uma
loja de fora por vez. Extraído de `diagnostics.py` (CH-2) sem mudança de
comportamento.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from statsmodels.stats.outliers_influence import OLSInfluence
from .models import FORMULA_ELASTICIDADE
from .diagnostics_base import _r



# --------------------------------------------------------------------------- E


def influencia(df: pd.DataFrame) -> dict:
    fit = smf.ols(FORMULA_ELASTICIDADE, data=df).fit()
    inf = OLSInfluence(fit)

    # The published headline interval. Every perturbation below is judged against
    # it: "the conclusion does not depend on store X" is only worth writing if
    # the refit without X still lands inside the interval the project published.
    ic = (
        smf.ols(FORMULA_ELASTICIDADE, data=df)
        .fit(cov_type="cluster", cov_kwds={"groups": df["loja"]})
        .conf_int()
        .loc["log_fluxo"]
        .to_numpy(dtype=float)
    )
    largura_ic = float(ic[1] - ic[0])

    n = int(fit.nobs)
    p = int(fit.df_model + 1)
    j = fit.model.exog_names.index("log_fluxo")

    cook = np.asarray(inf.cooks_distance[0], dtype=float)
    hat = np.asarray(inf.hat_matrix_diag, dtype=float)
    stud = np.asarray(inf.resid_studentized_external, dtype=float)
    dfbetas = np.asarray(inf.dfbetas[:, j], dtype=float)
    # dfbeta (unscaled) is exactly beta_completo - beta_sem_i, so "how much does
    # this one row move the elasticity" needs no refit and no approximation.
    delta_beta = np.asarray(inf.dfbeta[:, j], dtype=float)

    corte_cook = 4.0 / n
    corte_hat = 2.0 * p / n
    corte_dfbetas = 2.0 / np.sqrt(n)
    corte_stud = 3.0

    elasticidade = float(fit.params["log_fluxo"])
    ordem = df.reset_index(drop=True)

    def _linha(i: int) -> dict:
        return {
            "loja": str(ordem.loc[i, "loja"]),
            "mes_num": int(ordem.loc[i, "mes_num"]),
            "mes_nome": str(ordem.loc[i, "mes_nome"]),
            "cook": _r(cook[i]),
            "leverage": _r(hat[i]),
            "residuo_estudentizado": _r(stud[i], 3),
            "dfbetas_log_fluxo": _r(dfbetas[i]),
            "elasticidade_sem_esta_obs": _r(elasticidade - delta_beta[i]),
        }

    acima_cook = [_linha(i) for i in np.where(cook > corte_cook)[0]]
    acima_hat = [_linha(i) for i in np.where(hat > corte_hat)[0]]
    acima_stud = [_linha(i) for i in np.where(np.abs(stud) > corte_stud)[0]]
    acima_dfbetas = [_linha(i) for i in np.where(np.abs(dfbetas) > corte_dfbetas)[0]]

    # The refit that matters: drop everything Cook flags, re-estimate, publish
    # the delta. Decoration would stop at the list of flagged rows.
    marcadas = sorted({i for i in np.where(cook > corte_cook)[0]})
    if marcadas:
        restante = ordem.drop(index=marcadas)
        refit = smf.ols(FORMULA_ELASTICIDADE, data=restante).fit()
        elasticidade_sem = float(refit.params["log_fluxo"])
    else:
        elasticidade_sem = elasticidade

    i_pior = int(np.argmax(np.abs(delta_beta)))
    delta_max = float(abs(delta_beta[i_pior]))

    # Leave-one-STORE-out on the coefficient. With 10 stores this is the version
    # of the question that can actually move a conclusion; leave-one-row-out
    # cannot, and the two numbers together say so.
    por_loja = {}
    for loja in sorted(df["loja"].unique()):
        sub = df[df["loja"] != loja]
        por_loja[str(loja)] = _r(
            float(smf.ols(FORMULA_ELASTICIDADE, data=sub).fit().params["log_fluxo"])
        )
    valores = list(por_loja.values())
    loja_extrema = max(por_loja, key=lambda k: abs(por_loja[k] - elasticidade))
    desvio_loja = abs(por_loja[loja_extrema] - elasticidade)

    dentro = [elasticidade_sem, *valores]
    todas_dentro = all(ic[0] <= v <= ic[1] for v in dentro)
    fora = [
        v for v in dentro if not (ic[0] <= v <= ic[1])
    ]

    return {
        "pergunta": (
            "alguma observação — ou alguma loja — carrega sozinha a elasticidade publicada?"
        ),
        "elasticidade_completa": _r(elasticidade),
        "ic95_agrupado_por_loja": [_r(float(ic[0])), _r(float(ic[1]))],
        "ic95_largura": _r(largura_ic),
        "ic95_nota": (
            "o intervalo publicado em modelo_elasticidade.json['ic95']. Serve aqui de "
            "régua: uma reestimativa que continua dentro dele não muda nada que o "
            "projeto tenha afirmado; uma que sai dele muda."
        ),
        "cortes": {
            "cook": _r(corte_cook),
            "cook_regra": "4/n",
            "leverage": _r(corte_hat),
            "leverage_regra": "2p/n",
            "dfbetas": _r(corte_dfbetas),
            "dfbetas_regra": "2/√n",
            "residuo_estudentizado": corte_stud,
            "residuo_estudentizado_regra": "|t| > 3 (externamente estudentizado)",
        },
        "n_obs": n,
        "n_parametros": p,
        "acima_do_corte": {
            "cook": acima_cook,
            "leverage": acima_hat,
            "residuo_estudentizado": acima_stud,
            "dfbetas_log_fluxo": acima_dfbetas,
        },
        "contagem_acima_do_corte": {
            "cook": len(acima_cook),
            "leverage": len(acima_hat),
            "residuo_estudentizado": len(acima_stud),
            "dfbetas_log_fluxo": len(acima_dfbetas),
        },
        "maximos": {
            "cook": _r(float(cook.max())),
            "leverage": _r(float(hat.max())),
            "residuo_estudentizado_abs": _r(float(np.abs(stud).max()), 3),
            "dfbetas_log_fluxo_abs": _r(float(np.abs(dfbetas).max())),
        },
        "reestimativa_sem_as_marcadas_por_cook": {
            "n_removidas": len(marcadas),
            "n_restante": n - len(marcadas),
            "elasticidade": _r(elasticidade_sem),
            "variacao_absoluta": _r(abs(elasticidade_sem - elasticidade)),
            "variacao_pct": _r(
                100 * (elasticidade_sem - elasticidade) / elasticidade, 2
            ),
        },
        "observacao_que_mais_move_a_elasticidade": {
            **_linha(i_pior),
            "variacao_absoluta": _r(delta_max),
        },
        "elasticidade_deixando_uma_loja_de_fora": por_loja,
        "elasticidade_deixando_uma_loja_de_fora_faixa": [
            _r(min(valores)),
            _r(max(valores)),
        ],
        "loja_de_maior_impacto": {
            "loja": loja_extrema,
            "elasticidade_sem_ela": por_loja[loja_extrema],
            "variacao_absoluta": _r(desvio_loja),
        },
        "leitura": (
            f"{len(acima_cook)} das {n} observações passam do corte de Cook "
            f"({corte_cook:.4f}), {len(acima_hat)} passam do corte de alavancagem "
            f"({corte_hat:.4f}) e {len(acima_stud)} têm resíduo estudentizado acima de "
            f"{corte_stud:.0f} em módulo. Reestimando sem as marcadas por Cook, a "
            f"elasticidade vai de {elasticidade:.4f} para {elasticidade_sem:.4f} — "
            f"{abs(elasticidade_sem - elasticidade):.4f} de diferença, "
            f"{abs(100 * (elasticidade_sem - elasticidade) / elasticidade):.1f}% do "
            f"valor. A observação individual mais influente é "
            f"{_linha(i_pior)['loja']}/{_linha(i_pior)['mes_nome']} e, sozinha, move a "
            f"elasticidade em {delta_max:.4f}. Deixando uma LOJA INTEIRA de fora — o "
            f"corte que importa com apenas 10 lojas — a elasticidade fica na faixa "
            f"[{min(valores):.4f}, {max(valores):.4f}]; o pior caso é sem "
            f"{loja_extrema}, e ainda assim muda {desvio_loja:.4f}. "
            + (
                f"A régua honesta não é 'parece pouco', é o IC95 publicado "
                f"[{ic[0]:.4f}, {ic[1]:.4f}], de largura {largura_ic:.4f}: TODAS as "
                f"reestimativas acima caem dentro dele. A maior perturbação — remover "
                f"as {len(marcadas)} observações marcadas por Cook — vale "
                f"{100 * abs(elasticidade_sem - elasticidade) / largura_ic:.0f}% da "
                f"largura do intervalo, ou seja é do tamanho da incerteza que o projeto "
                f"já declara, não maior que ela. A conclusão 'elasticidade praticamente "
                f"unitária' NÃO depende de nenhuma loja nem de nenhum mês em particular, "
                f"e o campo `corr_por_loja_nota`, que afirmava isso sem medir, fica "
                f"sustentado."
                if todas_dentro
                else f"E aqui está o problema: {len(fora)} das reestimativas caem FORA "
                f"do IC95 publicado [{ic[0]:.4f}, {ic[1]:.4f}] — "
                f"{', '.join(f'{v:.4f}' for v in fora)}. A elasticidade de manchete "
                f"depende de quem está na amostra mais do que o intervalo publicado "
                f"admite, e `corr_por_loja_nota` está afirmando estabilidade que a "
                f"medição não confirma."
            )
        ),
        "leitura_alavancagem": (
            f"A alavancagem é uniforme por construção: o desenho é balanceado — 10 lojas "
            f"× 12 meses — então cada linha tem hat próximo de p/n = {p / n:.4f} e o "
            f"máximo observado é {hat.max():.4f}. Painel balanceado não produz ponto de "
            "alavanca; o que produz influência aqui é resíduo grande, não posição no "
            "espaço dos regressores."
        ),
        "ressalva_amostral": (
            "Cook e DFBETAS são exatos (não são assintóticos): `dfbeta` é literalmente "
            "β_completo − β_sem_i. O que 10 lojas fragilizam é o inverso — a "
            "reestimativa sem uma loja mexe em 1/10 da amostra e em um dos efeitos "
            "fixos, então ela é um teste severo, e é bom que a elasticidade sobreviva a "
            "ele."
        ),
    }
