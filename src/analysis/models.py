"""The two models. Separate, never stacked.

**Incondicional** — `log(vendas) ~ FE loja + FE mes_evento`. Answers "what does a
typical year look like", so it is the projection model. Because the 12 events sit
in 12 distinct months, `evento` and `mes` are the same regressor wearing two
names; the fixed effect is labelled `mes_evento` to keep that visible.

**Condicional** — `log(vendas) ~ FE loja + log(fluxo)`. Answers "what if flow
moves by X%", so it is the scenario model, and it is the actual answer to
requisito 3.

They are never combined. Flow is a mall-level seasonal signal (minimum
between-store correlation 0.876), so month fixed effects and log(flow) are
collinear; putting both in inflates the elasticity to ~1.36. That number is
computed here so it can be reported as a documented limitation rather than a
headline.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from statsmodels.stats.outliers_influence import variance_inflation_factor

from .io import MESES

FORMULA_SAZONAL = "log_vendas ~ C(loja) + C(mes_num)"
FORMULA_ELASTICIDADE = "log_vendas ~ C(loja) + log_fluxo"
FORMULA_SATURADA = "log_vendas ~ C(loja) + C(mes_num) + log_fluxo"


def vif_do_fluxo(fit) -> float:
    """VIF of `log_fluxo` in a fitted design.

    Lives here, next to the specifications, because `por_que_nao_empilhar` is a
    claim about collinearity and a claim about collinearity that publishes no VIF
    is prose. `src/analysis/diagnostics.py` computes the whole VIF table
    independently; `tests/analysis/test_diagnosticos.py` pins the two to agree, so the
    duplication cannot drift into two different numbers for one quantity.
    """
    i = list(fit.model.exog_names).index("log_fluxo")
    return float(variance_inflation_factor(np.asarray(fit.model.exog, dtype=float), i))


def _grade_completa(df: pd.DataFrame) -> pd.DataFrame:
    lojas = sorted(df["loja"].unique())
    meses = sorted(df["mes_num"].unique())
    return pd.DataFrame(
        [{"loja": l, "mes_num": m} for l in lojas for m in meses]
    )


def modelo_sazonal(df: pd.DataFrame) -> tuple[dict, object]:
    """Unconditional model: store level + a common monthly shape."""
    fit = smf.ols(FORMULA_SAZONAL, data=df).fit()

    # The design is balanced and additive in logs, so store and month effects
    # are read off a prediction grid rather than off dummy coefficients. That
    # makes them baseline-free: each is a deviation from the grand mean, and no
    # arbitrary reference store leaks into the JSON that CH-3 and CH-4 read.
    grade = _grade_completa(df)
    grade["pred"] = fit.predict(grade)
    media_geral = grade["pred"].mean()

    efeitos_loja = (
        grade.groupby("loja")["pred"].mean() - media_geral
    ).round(4).to_dict()
    efeito_mes = grade.groupby("mes_num")["pred"].mean() - media_geral
    multiplicadores_mes = {
        str(int(m)): round(float(np.exp(v)), 4) for m, v in efeito_mes.items()
    }

    mes_evento = (
        df[["mes_num", "mes_nome", "evento"]]
        .drop_duplicates()
        .sort_values("mes_num")
    )

    resumo = {
        "tipo": "log-linear FE loja + FE mes_evento",
        "formula": FORMULA_SAZONAL,
        "unidade": "log(vendas_m2); multiplicadores_mes já estão em escala multiplicativa",
        "r2_in_sample": round(float(fit.rsquared), 4),
        "r2_ajustado": round(float(fit.rsquared_adj), 4),
        "n_obs": int(fit.nobs),
        "n_parametros": int(fit.df_model + 1),
        "efeitos_loja": {k: float(v) for k, v in efeitos_loja.items()},
        "efeitos_loja_unidade": "desvio em log da média geral; exp(x) = multiplicador da loja",
        "multiplicadores_mes": multiplicadores_mes,
        "multiplicadores_mes_unidade": "1.0 = mês médio do ano; 1.35 = 35% acima do mês médio",
        "mes_para_evento": {
            str(int(r.mes_num)): {"mes_nome": r.mes_nome, "evento": r.evento}
            for r in mes_evento.itertuples()
        },
        "residuo_sigma": round(float(np.sqrt(fit.mse_resid)), 4),
        "residuo_sigma_unidade": "desvio padrão do resíduo em log; ~= erro proporcional",
    }
    return resumo, fit


def modelo_elasticidade(df: pd.DataFrame) -> tuple[dict, object]:
    """Conditional model: the elasticity of sales to visitor flow."""
    fit = smf.ols(FORMULA_ELASTICIDADE, data=df).fit()
    # Observations repeat within a store across 12 months, so the residuals are
    # serially correlated within store. The headline interval is clustered on
    # loja; the classical interval is reported next to it because with only 10
    # clusters the cluster-robust variance is itself downward biased.
    fit_cluster = smf.ols(FORMULA_ELASTICIDADE, data=df).fit(
        cov_type="cluster", cov_kwds={"groups": df["loja"]}
    )
    # The dominant dependence is cross-sectional within the month, not serial
    # within the store: footfall is a mall-level signal (min cross-store corr
    # 0.876), so the 10 observations of a month move together. Clustering on
    # month prices that in; computed here so the ressalva below is a measured
    # number, not a claim.
    fit_cluster_mes = smf.ols(FORMULA_ELASTICIDADE, data=df).fit(
        cov_type="cluster", cov_kwds={"groups": df["mes_num"]}
    )

    elasticidade = float(fit.params["log_fluxo"])
    ic_cluster = fit_cluster.conf_int().loc["log_fluxo"].to_numpy(dtype=float)
    ic_cluster_mes = fit_cluster_mes.conf_int().loc["log_fluxo"].to_numpy(dtype=float)
    ic_classico = fit.conf_int().loc["log_fluxo"].to_numpy(dtype=float)

    corr_por_loja = (
        df.groupby("loja")
        .apply(lambda d: d["vendas_m2"].corr(d["fluxo_mil"]), include_groups=False)
        .round(4)
        .to_dict()
    )

    # The specification that must NOT be the headline, computed so the warning
    # in the model card is a measured number and not a claim.
    fit_saturado = smf.ols(FORMULA_SATURADA, data=df).fit()
    elasticidade_saturada = float(fit_saturado.params["log_fluxo"])
    vif_sem_fe_mes = vif_do_fluxo(fit)
    vif_com_fe_mes = vif_do_fluxo(fit_saturado)

    # Minimum cross-store correlation of footfall — the measure of "footfall is a
    # mall-level signal". Computed here (insights.py computes the same thing for its
    # own block) so `por_que_nao_empilhar` below cites a number from this run.
    pivo_fluxo = df.pivot(index="mes_num", columns="loja", values="fluxo_mil")
    corr_fluxo = pivo_fluxo.corr().to_numpy()
    fora_da_diagonal = corr_fluxo[~np.eye(corr_fluxo.shape[0], dtype=bool)]
    corr_minima_entre_lojas = float(fora_da_diagonal.min())

    resumo = {
        "tipo": "log(vendas) ~ FE loja + log(fluxo)",
        "formula": FORMULA_ELASTICIDADE,
        "elasticidade": round(elasticidade, 4),
        "interpretacao": (
            f"+1% de fluxo está associado a +{elasticidade:.2f}% de vendas/m² na mesma "
            "loja. Praticamente unitária: o fluxo entra e gasta o de sempre."
        ),
        "ic95": [round(float(ic_cluster[0]), 4), round(float(ic_cluster[1]), 4)],
        "ic95_metodo": "erro-padrão agrupado por loja (10 clusters)",
        "ic95_classico": [round(float(ic_classico[0]), 4), round(float(ic_classico[1]), 4)],
        "ic95_cluster_mes": [
            round(float(ic_cluster_mes[0]), 4),
            round(float(ic_cluster_mes[1]), 4),
        ],
        # A versão anterior desta frase dizia que a dependência dominante era
        # transversal dentro do mês, "não serial dentro da loja". A segunda metade era
        # falsa, e o próprio repositório a media: o teste de Wooldridge em
        # `src/analysis/diagnostics.py` rejeita ausência de correlação serial. O bloco
        # `autocorrelacao` de reports/diagnosticos.json chegou a publicar a
        # contradição num campo à parte — ou seja, o projeto sabia, e o arquivo que o
        # leitor abre primeiro continuava afirmando o contrário.
        #
        # O p-valor NÃO é citado aqui de propósito: ele é medido em outro módulo, e
        # copiá-lo para cá criaria a segunda cópia de um número — exatamente o que
        # este projeto trata como defeito. A frase aponta para o arquivo.
        "ic95_ressalva": (
            "10 clusters é pouco; a variância agrupada é ela mesma viesada para baixo. "
            "Os três intervalos estão aqui de propósito — a conclusão (elasticidade "
            "próxima de 1) não muda entre eles. As duas dependências existem, e não "
            "são a mesma coisa. A serial dentro da loja está MEDIDA: o teste de "
            "Wooldridge rejeita ausência de correlação serial e o DW de painel fica "
            "abaixo de 2 (bloco `autocorrelacao` em reports/diagnosticos.json); é ela "
            "que o agrupamento por loja absorve. A transversal dentro do mês — o fluxo "
            "é sinal do shopping, e num mesmo mês as lojas sobem e descem juntas — "
            "está ARGUMENTADA e não testada: nenhum teste de dependência transversal "
            "foi rodado nesta base. Agrupando por mês o IC alarga para "
            f"[{ic_cluster_mes[0]:.2f}, {ic_cluster_mes[1]:.2f}] e passa a incluir "
            "1,0, o que reforça 'praticamente unitária'; o que não sobrevive é a "
            "precisão do IC por loja. O `ic95_classico` supõe ausência das duas, e a "
            "serial está medida — ele é estreito demais e está publicado como "
            "contraste, não como alternativa ao de manchete."
        ),
        "r2": round(float(fit.rsquared), 4),
        "n_obs": int(fit.nobs),
        "corr_por_loja": {k: float(v) for k, v in corr_por_loja.items()},
        "corr_por_loja_faixa": [
            round(float(min(corr_por_loja.values())), 4),
            round(float(max(corr_por_loja.values())), 4),
        ],
        "corr_por_loja_nota": (
            "correlação de Pearson entre vendas_m2 e fluxo_mil dentro de cada loja, "
            "12 pontos por loja. As 10 lojas ficam na mesma faixa estreita, então a "
            "elasticidade não vem de uma ou duas lojas puxando o ajuste."
        ),
        "aviso": (
            "não incluir FE de mês junto com log(fluxo): são colineares e a "
            f"elasticidade infla para ~{elasticidade_saturada:.2f}"
        ),
        "elasticidade_com_fe_mes": round(elasticidade_saturada, 4),
        "elasticidade_com_fe_mes_r2": round(float(fit_saturado.rsquared), 4),
        # Os dois números saem do ajuste, não da memória de quem escreveu a frase.
        # Estavam fixos em "0.876" e "sobe acima de 1" — valores da base do empregador
        # que sobreviveram à troca pelo substituto sintético. Renderizado sobre o
        # sintético, o texto contradizia o campo `elasticidade_com_fe_mes` logo acima,
        # no mesmo objeto. Num projeto cuja postura é "todo número tem fonte", quem
        # conferisse um deles achava dois números discordando lado a lado.
        "por_que_nao_empilhar": (
            f"O fluxo é sinal sazonal do shopping — correlação mínima entre lojas "
            f"{corr_minima_entre_lojas:.3f}. FE de mês e log(fluxo) medem quase a mesma "
            f"coisa; com os dois no modelo o coeficiente do fluxo passa a absorver "
            f"desvio idiossincrático e vai para {elasticidade_saturada:.4f}. O modelo "
            f"saturado ajusta melhor e informa pior."
        ),
        # O número que faltava debaixo da frase acima. `por_que_nao_empilhar`
        # afirmava colinearidade e publicava só o efeito dela (a elasticidade
        # inflada) — nunca a medida dela. Um revisor que quisesse conferir a
        # afirmação tinha de refazer a álgebra do desenho por conta própria.
        # O bloco completo (VIF por regressor, GVIF por termo, número de
        # condição) está em reports/diagnosticos.json; estes dois campos ficam
        # aqui porque é aqui que a afirmação mora.
        "vif_log_fluxo": round(vif_sem_fe_mes, 4),
        "vif_log_fluxo_com_fe_mes": round(vif_com_fe_mes, 4),
        "vif_nota": (
            f"Fator de inflação da variância de log(fluxo). Sozinho no modelo condicional "
            f"ele é {vif_sem_fe_mes:.2f}; acrescentando FE de mês vai para "
            f"{vif_com_fe_mes:.2f} — {vif_com_fe_mes / vif_sem_fe_mes:.1f}x, e o "
            f"erro-padrão do coeficiente é multiplicado por "
            f"{np.sqrt(vif_com_fe_mes / vif_sem_fe_mes):.1f}. Corte usual: 10. É a "
            "medida da colinearidade que `por_que_nao_empilhar` afirma. Diagnóstico "
            "completo em reports/diagnosticos.json."
        ),
    }
    return resumo, fit
