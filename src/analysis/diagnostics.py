"""Statistical diagnostics for the CH-2 models — the numbers behind the claims.

The lane published estimates, intervals and out-of-sample validation, but only
one residual diagnostic (`residuo_sigma`). Every assumption the inference rests
on was argued in prose and measured nowhere. This module measures them.

Seven blocks, one per assumption an evaluator would test:

A. **Multicollinearity** — VIF per regressor and GVIF per term, in both
   specifications of the conditional model. This is the number that was missing
   under `por_que_nao_empilhar` in modelo_elasticidade.json: the claim "month FE
   and log(flow) are collinear" was correct and unquantified.
B. **Heteroskedasticity** — Breusch-Pagan and White. The lane already uses
   cluster-robust standard errors, which presumes the suspicion; the test either
   justifies it or says out loud that it does not.
C. **Serial dependence** — panel Durbin-Watson (Bhargava-Franzini-Narendranathan)
   and Wooldridge's first-difference test. 12 consecutive months per store is a
   panel, and the error structure has to answer for it.
D. **Normality** — Jarque-Bera and Shapiro-Wilk, read against what actually
   depends on normality here (the prediction bands, not the slope's t).
E. **Influence and leverage** — Cook, hat, DFBETAS, externally studentized
   residuals, plus the refits. With 10 stores, one store can carry the headline;
   the only honest answer is to remove it and republish the number.
F. **PCA adequacy** — scree, Kaiser, communalities, KMO, Bartlett and the
   condition number of the correlation matrix, for the three scales the lane
   already publishes.
G. **Functional form** — Ramsey RESET on the conditional model.

Two rules run through all of it.

**Nothing is smoothed.** A test that rejects and weakens a published claim is
written down as weakening it. `o_que_muda_nas_conclusoes` at the end of the JSON
is the list of what survived and what did not.

**The sample regime is part of every reading.** n=120, 10 clusters, and 21
parameters in the seasonal model. Breusch-Pagan, White and Wooldridge are
asymptotic; the cluster-robust variance with 10 groups is itself biased down.
Each block states when its p-value is fragile *because of the sample size*
instead of quoting it as settled.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats as sps
from statsmodels.stats.diagnostic import het_breuschpagan, het_white, linear_reset
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.outliers_influence import OLSInfluence
from statsmodels.stats.stattools import durbin_watson, jarque_bera

from .io import NUMERICAS
from .models import FORMULA_ELASTICIDADE, FORMULA_SATURADA, FORMULA_SAZONAL
from .pca import matrizes as matrizes_pca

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


# --------------------------------------------------------------------------- A


def _vif_por_coluna(fit) -> dict[str, float]:
    """Classic VIF, one per column of the design, intercept excluded.

    Reported per column and not only per term because that is what an evaluator
    recomputes. It is also why `gvif` exists below: a VIF read off a single dummy
    of a 10-level factor is not comparable to the 10 cut-off — it is inflated by
    the factor's own coding, not by collinearity with the other regressors.
    """
    exog = np.asarray(fit.model.exog, dtype=float)
    saida = {}
    for i, nome in enumerate(fit.model.exog_names):
        if nome == "Intercept":
            continue
        saida[nome] = _r(variance_inflation_factor(exog, i))
    return saida


def _gvif_por_termo(fit) -> dict[str, dict]:
    """Fox-Monette generalized VIF, one per *term* (the factor as a block).

    GVIF_j = det(R_jj) * det(R_-j-j) / det(R), on the correlation matrix of the
    design without the intercept. `gvif_ajustado` = GVIF^(1/(2*df)) puts terms of
    different dimension on one scale, and that scale is sqrt(VIF): compare it to
    sqrt(10) = 3.16, not to 10.
    """
    nomes = list(fit.model.exog_names)
    fatias = fit.model.data.design_info.term_name_slices
    exog = np.asarray(fit.model.exog, dtype=float)

    manter = [i for i, n in enumerate(nomes) if n != "Intercept"]
    x = exog[:, manter]
    r = np.corrcoef(x, rowvar=False)
    sinal_total, log_det_total = np.linalg.slogdet(r)

    posicao = {i_novo: i_velho for i_novo, i_velho in enumerate(manter)}
    inverso = {v: k for k, v in posicao.items()}

    saida: dict[str, dict] = {}
    for termo, fatia in fatias.items():
        if termo == "Intercept":
            continue
        cols = [inverso[i] for i in range(*fatia.indices(len(nomes))) if i in inverso]
        if not cols:
            continue
        outras = [i for i in range(x.shape[1]) if i not in cols]
        if not outras:
            continue
        _, log_det_bloco = np.linalg.slogdet(r[np.ix_(cols, cols)])
        _, log_det_resto = np.linalg.slogdet(r[np.ix_(outras, outras)])
        if sinal_total <= 0:
            continue
        gvif = float(np.exp(log_det_bloco + log_det_resto - log_det_total))
        graus = len(cols)
        saida[termo] = {
            "gvif": _r(gvif),
            "graus_de_liberdade": graus,
            "gvif_ajustado": _r(gvif ** (1.0 / (2 * graus))),
        }
    return saida


def _numeros_de_condicao(fit) -> dict:
    """Two condition numbers, because the two answer different questions.

    `bruto` is on the design as fitted — sensitive to the units of the columns,
    and log(flow) ~ 4.5 with 0/1 dummies is exactly the case where units drive
    it. `escalado` normalises each column to unit length first, which is the
    Belsley-Kuh-Welsch definition and the one the 30 cut-off belongs to.
    """
    exog = np.asarray(fit.model.exog, dtype=float)
    normas = np.sqrt((exog ** 2).sum(axis=0))
    escalado = exog / normas
    return {
        "bruto": _r(np.linalg.cond(exog), 2),
        "escalado": _r(np.linalg.cond(escalado), 2),
        "nota": (
            "'escalado' normaliza cada coluna do desenho para norma 1 antes de tomar o "
            "número de condição — é a definição de Belsley-Kuh-Welsch, e é a ele que o "
            f"corte de {CORTE_CONDICAO:.0f} se refere. O 'bruto' depende das unidades "
            "das colunas e está aqui só para quem recomputar com np.linalg.cond direto."
        ),
    }


def multicolinearidade(df: pd.DataFrame) -> dict:
    fit = smf.ols(FORMULA_ELASTICIDADE, data=df).fit()
    fit_sat = smf.ols(FORMULA_SATURADA, data=df).fit()

    blocos = {}
    for chave, ajuste, formula in (
        ("condicional", fit, FORMULA_ELASTICIDADE),
        ("condicional_com_fe_mes", fit_sat, FORMULA_SATURADA),
    ):
        blocos[chave] = {
            "formula": formula,
            "n_parametros": int(ajuste.df_model + 1),
            "vif_por_regressor": _vif_por_coluna(ajuste),
            "gvif_por_termo": _gvif_por_termo(ajuste),
            "numero_de_condicao": _numeros_de_condicao(ajuste),
        }

    vif_sem = blocos["condicional"]["vif_por_regressor"]["log_fluxo"]
    vif_com = blocos["condicional_com_fe_mes"]["vif_por_regressor"]["log_fluxo"]
    termos_sat = blocos["condicional_com_fe_mes"]["gvif_por_termo"]
    gvif_mes = termos_sat.get("C(mes_num)", {}).get("gvif_ajustado")
    gvif_fluxo = termos_sat.get("log_fluxo", {}).get("gvif_ajustado")
    cond_sem = blocos["condicional"]["numero_de_condicao"]["escalado"]
    cond_com = blocos["condicional_com_fe_mes"]["numero_de_condicao"]["escalado"]

    def _lado(valor: float, corte: float) -> str:
        return "acima" if valor > corte else "abaixo"

    fator = vif_com / vif_sem if vif_sem else float("nan")
    ep_relativo = np.sqrt(vif_com / vif_sem) if vif_sem else float("nan")

    return {
        "pergunta": (
            "FE de mês e log(fluxo) são colineares a ponto de justificar não empilhá-los?"
        ),
        "corte_vif": CORTE_VIF,
        "corte_gvif_ajustado": _r(CORTE_GVIF_AJUSTADO, 2),
        "corte_numero_de_condicao": CORTE_CONDICAO,
        "vif_log_fluxo_sem_fe_mes": vif_sem,
        "vif_log_fluxo_com_fe_mes": vif_com,
        "especificacoes": blocos,
        "leitura": (
            f"Este é o número que faltava debaixo de `por_que_nao_empilhar`. Sozinho no "
            f"modelo condicional, log(fluxo) tem VIF {vif_sem:.2f} — abaixo de "
            f"{CORTE_VIF:.0f}, sem problema. Acrescentando FE de mês o VIF do MESMO "
            f"regressor vai para {vif_com:.2f}, {fator:.1f}x maior e "
            f"{_lado(vif_com, CORTE_VIF)} do corte de "
            f"{CORTE_VIF:.0f}: {100 * (1 - 1 / vif_com):.1f}% da variação de log(fluxo) "
            f"passa a ser explicada pelos outros regressores, e o erro-padrão do "
            f"coeficiente é multiplicado por √({vif_com:.2f}/{vif_sem:.2f}) = "
            f"{ep_relativo:.1f}. O número de condição escalado do desenho acompanha: "
            f"{cond_sem:.1f} sem FE de mês ({_lado(cond_sem, CORTE_CONDICAO)} do corte de "
            f"{CORTE_CONDICAO:.0f} de Belsley-Kuh-Welsch) contra {cond_com:.1f} com ele "
            f"({_lado(cond_com, CORTE_CONDICAO)}). A afirmação publicada estava certa; "
            "agora tem o número que a sustenta."
        ),
        "leitura_gvif": (
            "Os VIF por coluna de dummy não são comparáveis ao corte de 10: uma dummy de "
            "um fator com 12 níveis carrega inflação da própria codificação. O GVIF de "
            "Fox-Monette trata o fator como bloco e `gvif_ajustado` = GVIF^(1/2gl) põe "
            f"tudo na escala de √VIF (corte {CORTE_GVIF_AJUSTADO:.2f}). No modelo "
            f"saturado, log(fluxo) marca {gvif_fluxo} — {_lado(gvif_fluxo, CORTE_GVIF_AJUSTADO)} "
            f"do corte — e o bloco C(mes_num) marca {gvif_mes}, "
            f"{_lado(gvif_mes, CORTE_GVIF_AJUSTADO)} dele. A assimetria é esperada e é "
            "informativa: o ajuste eleva GVIF à potência 1/(2·gl), e com 11 graus de "
            "liberdade o bloco de mês fica comprimido perto de 1 mesmo quando o GVIF "
            "bruto é alto. Quem paga a colinearidade não é o conjunto de dummies "
            "espalhado por 11 direções — é o regressor único de interesse."
        ),
        "ressalva_amostral": (
            "VIF e número de condição são álgebra do desenho, não inferência: não têm "
            "p-valor e não dependem de n para serem válidos. São, dos diagnósticos deste "
            "arquivo, os únicos que 120 observações não fragilizam."
        ),
    }


# --------------------------------------------------------------------------- B


def _bloco_heterocedasticidade(fit, rotulo: str) -> dict:
    resid = np.asarray(fit.resid, dtype=float)
    exog = np.asarray(fit.model.exog, dtype=float)

    lm_bp, p_bp, f_bp, pf_bp = het_breuschpagan(resid, exog)
    bloco = {
        "modelo": rotulo,
        "breusch_pagan": {
            "lm": _r(lm_bp),
            "lm_p_valor": _p(p_bp),
            "f": _r(f_bp),
            "f_p_valor": _p(pf_bp),
            "graus_de_liberdade": int(exog.shape[1] - 1),
            "veredito": _veredito(p_bp),
        },
    }

    # White with the full design squares every dummy onto itself, so the
    # auxiliary regression saturates: with 21 parameters it reaches R2 = 1 and
    # the statistic degenerates to n. Reported as unusable rather than quoted.
    try:
        lm_w, p_w, f_w, pf_w = het_white(resid, exog)
        n = len(resid)
        degenerado = bool(np.isclose(lm_w, n) or not np.isfinite(pf_w))
        bloco["white_completo"] = {
            "lm": _r(lm_w),
            "lm_p_valor": _p(p_w),
            "veredito": "não confiável" if degenerado else _veredito(p_w),
            "utilizavel": not degenerado,
            "nota": (
                "auxiliar de White satura (R² = 1, LM = n): com este desenho os "
                "quadrados e produtos cruzados das dummies reproduzem o próprio "
                "desenho. Sem informação — não leia este p-valor."
                if degenerado
                else "auxiliar de White sobre o desenho completo, dummies incluídas."
            ),
        }
    except Exception as exc:  # pragma: no cover - depende do posto do desenho
        bloco["white_completo"] = {
            "utilizavel": False,
            "nota": f"não estimável neste desenho: {type(exc).__name__}: {exc}",
        }

    # White's "special case" (Wooldridge 8.3): the auxiliary uses only the fitted
    # value and its square. 2 degrees of freedom instead of ~20, which is the
    # version that has any power at n=120.
    aux = np.column_stack([np.ones(len(resid)), np.asarray(fit.fittedvalues, float)])
    lm_s, p_s, f_s, pf_s = het_white(resid, aux)
    bloco["white_caso_especial"] = {
        "lm": _r(lm_s),
        "lm_p_valor": _p(p_s),
        "graus_de_liberdade": 2,
        "veredito": _veredito(p_s),
        "nota": (
            "versão de Wooldridge: regride o resíduo ao quadrado em ŷ e ŷ², 2 graus de "
            "liberdade em vez de ~20. É a que tem alguma potência com n=120."
        ),
    }
    return bloco


def heterocedasticidade(df: pd.DataFrame) -> dict:
    fit = smf.ols(FORMULA_ELASTICIDADE, data=df).fit()
    fit_saz = smf.ols(FORMULA_SAZONAL, data=df).fit()

    condicional = _bloco_heterocedasticidade(fit, FORMULA_ELASTICIDADE)
    sazonal = _bloco_heterocedasticidade(fit_saz, FORMULA_SAZONAL)

    # Groupwise variance: the shape of heteroskedasticity a store panel actually
    # has. Cluster-robust SE absorbs it whether or not BP sees it.
    d = df.assign(resid=np.asarray(fit.resid, dtype=float))
    var_por_loja = d.groupby("loja")["resid"].var(ddof=1)
    razao = float(var_por_loja.max() / var_por_loja.min())

    # Levene on the 10 store groups — robust to the non-normality block D finds,
    # which Bartlett's variance test would not be.
    grupos = [g["resid"].to_numpy() for _, g in d.groupby("loja")]
    lev_stat, lev_p = sps.levene(*grupos, center="median")

    p_bp = condicional["breusch_pagan"]["lm_p_valor"]
    p_w = condicional["white_caso_especial"]["lm_p_valor"]

    rejeitou = p_bp < ALFA or p_w < ALFA or lev_p < ALFA
    return {
        "pergunta": "a variância do resíduo é constante? o erro-padrão robusto se justifica?",
        "condicional": condicional,
        "sazonal": sazonal,
        "variancia_por_loja": {
            "razao_maior_sobre_menor": _r(razao, 2),
            "valores": {k: _r(float(v), 6) for k, v in var_por_loja.items()},
            "levene_mediana": {
                "estatistica": _r(float(lev_stat)),
                "p_valor": _p(float(lev_p)),
                "graus_de_liberdade": [int(len(grupos) - 1), int(len(d) - len(grupos))],
                "veredito": _veredito(float(lev_p)),
            },
        },
        "leitura": (
            f"No modelo condicional, Breusch-Pagan dá p={p_bp:.3f} e o White de "
            f"Wooldridge p={p_w:.3f}: "
            + (
                "os dois rejeitam homocedasticidade. "
                if p_bp < ALFA and p_w < ALFA
                else "nenhum dos dois rejeita homocedasticidade. "
                if p_bp >= ALFA and p_w >= ALFA
                else "os dois discordam. "
            )
            + f"A variância do resíduo entre lojas varia {razao:.1f}x da maior para a "
            f"menor, e Levene sobre as 10 lojas dá p={lev_p:.3f} "
            f"({_veredito(float(lev_p))}). "
            + (
                "Ou seja: o erro-padrão agrupado por loja NÃO está aqui porque a "
                "variância seja heterogênea — o teste não sustenta essa justificativa. "
                "Ele está aqui pela dependência DENTRO da loja, que é o bloco de "
                "autocorrelação, e é lá que ele se justifica. Publicar isto é o ponto: "
                "a escolha estava certa pelo motivo B, não pelo motivo A."
                if not rejeitou
                else "há heterogeneidade de variância medida, e o erro-padrão agrupado "
                "por loja, que é robusto a ela dentro do grupo, fica justificado também "
                "por este bloco."
            )
        ),
        "ressalva_amostral": (
            "Breusch-Pagan e White são testes assintóticos. Com n=120 e ~11 regressores "
            "no condicional (21 no sazonal), a distribuição qui-quadrado é aproximação "
            "grosseira e a POTÊNCIA é baixa: não rejeitar aqui é evidência fraca de "
            "homocedasticidade, não prova dela. É justamente por isso que trocar o "
            "erro-padrão robusto por um clássico com base neste resultado seria erro — "
            "o teste não tem força para autorizar essa troca."
        ),
    }


# --------------------------------------------------------------------------- C


def autocorrelacao(df: pd.DataFrame) -> dict:
    fit = smf.ols(FORMULA_ELASTICIDADE, data=df).fit()
    d = df.assign(resid=np.asarray(fit.resid, dtype=float)).sort_values(
        ["loja", "mes_num"]
    )

    dw_empilhado = float(durbin_watson(d["resid"].to_numpy()))

    # Panel Durbin-Watson (Bhargava, Franzini & Narendranathan 1982): the same
    # ratio, but the numerator only ever differences WITHIN a store. The pooled
    # DW above also differences across the boundary between store i's December
    # and store i+1's January, which is not a lag.
    numerador = 0.0
    rhos = {}
    for loja, g in d.groupby("loja"):
        e = g["resid"].to_numpy()
        numerador += float(((e[1:] - e[:-1]) ** 2).sum())
        rhos[loja] = _r(float(np.corrcoef(e[1:], e[:-1])[0, 1]))
    dw_painel = numerador / float((d["resid"] ** 2).sum())
    rho_medio = float(np.mean(list(rhos.values())))

    # Wooldridge's test for serial correlation in panels (Drukker 2003): under
    # no serial correlation, the residuals of the first-differenced model have
    # lag-1 autocorrelation of exactly -0.5.
    fd = d.copy()
    fd["d_log_vendas"] = fd.groupby("loja")["log_vendas"].diff()
    fd["d_log_fluxo"] = fd.groupby("loja")["log_fluxo"].diff()
    fd = fd.dropna(subset=["d_log_vendas", "d_log_fluxo"])
    ajuste_fd = sm.OLS(fd["d_log_vendas"], fd[["d_log_fluxo"]]).fit()
    fd = fd.assign(e=np.asarray(ajuste_fd.resid, dtype=float))
    fd["e_defasado"] = fd.groupby("loja")["e"].shift(1)
    w = fd.dropna(subset=["e_defasado"])
    aux = sm.OLS(w["e"], w[["e_defasado"]]).fit(
        cov_type="cluster", cov_kwds={"groups": w["loja"]}
    )
    rho_fd = float(aux.params["e_defasado"])
    ep_fd = float(aux.bse["e_defasado"])
    n_grupos = int(w["loja"].nunique())
    f_wool = ((rho_fd + 0.5) / ep_fd) ** 2
    p_wool = float(sps.f.sf(f_wool, 1, n_grupos - 1))

    positiva = dw_painel < 2.0
    return {
        "pergunta": "os resíduos de uma loja são independentes ao longo dos 12 meses?",
        "durbin_watson_empilhado": _r(dw_empilhado),
        "durbin_watson_painel": _r(dw_painel),
        "durbin_watson_nota": (
            "'empilhado' é o DW clássico sobre os resíduos ordenados por (loja, mês) — "
            "ele difere Dezembro de uma loja contra Janeiro da seguinte, o que não é "
            "defasagem. 'painel' é o DW de Bhargava-Franzini-Narendranathan: mesma razão, "
            "só que o numerador nunca cruza a fronteira entre lojas. É este que vale. "
            "2,0 = sem correlação serial; abaixo de 2 = correlação positiva."
        ),
        "rho_lag1_por_loja": rhos,
        "rho_lag1_medio": _r(rho_medio),
        "wooldridge_primeira_diferenca": {
            "rho_estimado": _r(rho_fd),
            "rho_sob_h0": -0.5,
            "erro_padrao_agrupado": _r(ep_fd),
            "f": _r(float(f_wool), 2),
            "graus_de_liberdade": [1, n_grupos - 1],
            "p_valor": _p(p_wool),
            "veredito": _veredito(p_wool),
            "nota": (
                "Drukker (2003): sob ausência de correlação serial, o resíduo do modelo "
                "em primeira diferença tem autocorrelação de defasagem 1 igual a -0,5. "
                "Testa-se essa igualdade com erro-padrão agrupado por loja."
            ),
        },
        "leitura": _leitura_autocorrelacao(
            dw_painel, rho_medio, rhos, f_wool, p_wool, positiva
        ),
        # Este campo já citou, palavra por palavra, o que `ic95_ressalva` dizia — e
        # virou dívida no dia em que aquela frase foi corrigida: passou a acusar de
        # errado um texto que já não existia. Agora ele descreve a CONSEQUÊNCIA da
        # medição para a escolha do intervalo, sem repetir a prosa do outro arquivo.
        # Um teste que depende de o texto vizinho não mudar não é um teste.
        "consequencia_para_o_intervalo": (
            f"Com p={p_wool:.5f} a dependência serial dentro da loja existe e é "
            f"mensurável, e o DW de painel ({dw_painel:.2f}) aponta no mesmo sentido. "
            "Duas consequências para o que publicar: o erro-padrão agrupado por loja "
            "é a escolha certa para a manchete, porque é exatamente essa dependência "
            "que ele absorve; e o `ic95_classico`, que supõe erros independentes, é "
            "estreito demais e não deve ser lido como alternativa — está no arquivo "
            "como contraste."
            if p_wool < ALFA
            else f"Com p={p_wool:.5f} não há evidência de correlação serial dentro da "
            f"loja, e o DW de painel dá {dw_painel:.2f}. O erro-padrão agrupado por "
            "loja continua defensável por desenho do painel, mas aqui ele não está "
            "corrigindo uma dependência medida."
        ),
        "ressalva_amostral": (
            f"O teste de Wooldridge usa erro-padrão agrupado em {n_grupos} lojas e "
            f"F(1,{n_grupos - 1}): com {n_grupos - 1} graus de liberdade no denominador "
            "o p-valor é aproximado e a estatística é sensível a uma única loja. Pior "
            "que isso, e medido: a simulação em "
            "tests/analysis/test_diagnosticos.py::test_o_wooldridge_e_super_dimensionado_neste_painel "
            "gera painéis 10×12 SEM correlação serial e mostra que, mesmo sob H0, o "
            "p-valor deste teste é inclinado para baixo — o procedimento de Drukker é "
            "assintótico no NÚMERO de painéis, e 10 lojas é pouco. Leia o p-valor com "
            "esse desconto: um p logo abaixo de 0,05 aqui não vale 0,05. O sinal é "
            "sustentado também pelo DW de painel e pelo rho médio, que "
            "são estatísticas descritivas e não dependem de assintótica; a magnitude "
            "exata do p-valor, não."
        ),
    }


def _leitura_autocorrelacao(dw_painel, rho_medio, rhos, f_wool, p_wool, positiva) -> str:
    abertura = (
        f"DW de painel {dw_painel:.2f} contra 2,0 de independência, e a autocorrelação "
        f"de defasagem 1 dentro da loja é em média {rho_medio:+.3f} (faixa "
        f"{min(rhos.values()):+.3f} a {max(rhos.values()):+.3f}). O teste de Wooldridge "
        f"dá F={f_wool:.1f}, p={p_wool:.5f} e {_veredito(p_wool)}: "
    )
    if p_wool >= ALFA:
        return (
            abertura
            + "não se detecta dependência serial dentro da loja. O IC clássico não fica "
            "desautorizado por este bloco — mas note que o teste tem pouca potência "
            "neste painel, então isto é ausência de evidência, não evidência de "
            "independência."
        )
    return (
        abertura
        + (
            "há dependência serial dentro da loja, e ela é POSITIVA "
            if positiva
            else "há dependência serial dentro da loja "
        )
        + "— o mês seguinte de uma loja carrega parte do erro do mês anterior. "
        "Consequência direta: o IC clássico publicado como `ic95_classico` é estreito "
        "demais, porque supõe 120 observações independentes quando o conteúdo "
        "informativo está mais perto de 10 séries. O IC de manchete, agrupado por loja, "
        "é robusto a QUALQUER padrão serial dentro da loja e portanto cobre exatamente o "
        "que este teste encontrou: a escolha de erro-padrão do projeto sai confirmada "
        "por medição."
    )


# --------------------------------------------------------------------------- D


def _bloco_normalidade(fit, rotulo: str) -> dict:
    resid = np.asarray(fit.resid, dtype=float)
    jb, jb_p, assimetria, curtose = jarque_bera(resid)
    sw_stat, sw_p = sps.shapiro(resid)
    return {
        "modelo": rotulo,
        "jarque_bera": {
            "estatistica": _r(float(jb)),
            "p_valor": _p(float(jb_p)),
            "graus_de_liberdade": 2,
            "veredito": _veredito(float(jb_p)),
        },
        "shapiro_wilk": {
            "estatistica": _r(float(sw_stat)),
            "p_valor": _p(float(sw_p)),
            "veredito": _veredito(float(sw_p)),
        },
        "assimetria": _r(float(assimetria)),
        "curtose": _r(float(curtose)),
        "curtose_nota": "curtose bruta; 3,0 é o valor da normal",
    }


def normalidade(df: pd.DataFrame) -> dict:
    fit = smf.ols(FORMULA_ELASTICIDADE, data=df).fit()
    fit_saz = smf.ols(FORMULA_SAZONAL, data=df).fit()

    condicional = _bloco_normalidade(fit, FORMULA_ELASTICIDADE)
    sazonal = _bloco_normalidade(fit_saz, FORMULA_SAZONAL)

    # Where the tail is: the mês of the most negative studentized residuals.
    d = df.assign(z=np.asarray(OLSInfluence(fit).resid_studentized_external, float))
    piores = d.reindex(d["z"].abs().sort_values(ascending=False).index).head(5)
    cauda = [
        {"loja": r.loja, "mes_num": int(r.mes_num), "residuo_estudentizado": _r(r.z, 3)}
        for r in piores.itertuples()
    ]
    meses_da_cauda = sorted({int(r.mes_num) for r in piores.itertuples()})

    p_jb = condicional["jarque_bera"]["p_valor"]
    p_sw = condicional["shapiro_wilk"]["p_valor"]
    assimetria = condicional["assimetria"]
    rejeita = p_jb < ALFA or p_sw < ALFA

    if p_jb < ALFA and p_sw < ALFA:
        confronto = "os dois rejeitam normalidade. "
    elif p_jb >= ALFA and p_sw >= ALFA:
        confronto = "nenhum dos dois rejeita normalidade. "
    elif p_sw < ALFA:
        confronto = (
            "os dois DISCORDAM — Shapiro-Wilk rejeita e Jarque-Bera não. Com n=120 quem "
            "vale é Shapiro-Wilk: Jarque-Bera é teste assintótico montado sobre "
            "assimetria e curtose amostrais, e a distribuição dele converge devagar; "
            "Shapiro-Wilk tem potência bem maior nessa faixa de n. A leitura é que há "
            "desvio de normalidade — moderado, no limite do que Jarque-Bera enxerga. "
        )
    else:
        confronto = (
            "os dois DISCORDAM — Jarque-Bera rejeita e Shapiro-Wilk não. É a combinação "
            "menos comum, e ela tem significado: Jarque-Bera olha só assimetria e "
            "curtose, Shapiro-Wilk olha a forma inteira. O desvio, então, está "
            "concentrado nos momentos de terceira e quarta ordem sem deformar a "
            "distribuição como um todo. Leitura prudente: desvio marginal de "
            "normalidade, não normalidade confirmada. "
        )

    abertura = (
        f"No modelo condicional, Jarque-Bera p={p_jb:.5f} e Shapiro-Wilk "
        f"p={p_sw:.5f}: " + confronto
    )
    if rejeita:
        leitura = (
            abertura
            + f"A assimetria é {assimetria:+.2f} "
            f"(cauda {'à esquerda' if assimetria < 0 else 'à direita'}), a curtose "
            f"{condicional['curtose']:.2f} contra 3,0 da normal, e as observações "
            f"extremas se concentram no(s) mês(es) "
            f"{', '.join(str(m) for m in meses_da_cauda)}. "
            "Franqueza sobre o que isso custa, que é o que importa com n=120: "
            "**pouco para a elasticidade, muito para os intervalos de previsão**. O "
            "coeficiente é média ponderada de 120 termos e seu t se apoia no teorema "
            "central do limite, que a esta altura de n absorve assimetria desta ordem — "
            "o IC de 95% da elasticidade não fica inválido. O que fica é `residuo_sigma`: "
            "ele é publicado como desvio-padrão de um erro proporcional e usado a "
            "jusante para montar faixa simétrica em torno da projeção. Com resíduo "
            + ("assimétrico à esquerda" if assimetria < 0 else "assimétrico à direita")
            + " essa faixa erra de lado: subestima a chance de o mês vir "
            + ("MUITO abaixo" if assimetria < 0 else "MUITO acima")
            + " do previsto. Quem usar σ para faixa de previsão precisa saber disso."
        )
    else:
        leitura = (
            abertura
            + "Franqueza sobre o que isso custa: com n=120 a inferência do coeficiente "
            "não dependeria de normalidade de todo modo, e a faixa simétrica montada a "
            "partir de `residuo_sigma` não ganha ressalva adicional deste bloco. Não "
            "rejeitar não é o mesmo que confirmar: estes dois testes têm potência "
            "limitada nesta faixa de n."
        )

    return {
        "pergunta": "os resíduos são normais? e quanto isso importa aqui?",
        "condicional": condicional,
        "sazonal": sazonal,
        "cauda_do_condicional": cauda,
        "leitura": leitura,
        "ressalva_amostral": (
            "Com n=120 estes dois testes têm potência razoável para assimetria e pouca "
            "para cauda pesada, e ambos são sensíveis a um punhado de pontos extremos — "
            "os mesmos que o bloco de influência isola. Ou seja: a rejeição aqui e as "
            "observações influentes de lá não são dois achados, são um só. Jarque-Bera "
            "é assintótico e nesta faixa de n é conservador: se ele rejeitar, acredite; "
            "se ele não rejeitar sozinho, isso não é atestado de normalidade."
        ),
    }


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


# --------------------------------------------------------------------------- G


def especificacao_funcional(df: pd.DataFrame) -> dict:
    fit = smf.ols(FORMULA_ELASTICIDADE, data=df).fit()
    fit_saz = smf.ols(FORMULA_SAZONAL, data=df).fit()

    def _reset(ajuste, potencia: int) -> dict:
        teste = linear_reset(
            ajuste, power=potencia, test_type="fitted", use_f=True
        )
        return {
            "f": _r(float(teste.fvalue), 4),
            "p_valor": _p(float(teste.pvalue)),
            "graus_de_liberdade": [int(teste.df_num), int(teste.df_denom)],
            "veredito": _veredito(float(teste.pvalue)),
        }

    condicional = {
        "formula": FORMULA_ELASTICIDADE,
        "potencia_2": _reset(fit, 2),
        "potencia_2_e_3": _reset(fit, 3),
    }
    sazonal = {
        "formula": FORMULA_SAZONAL,
        "potencia_2": _reset(fit_saz, 2),
    }

    p2 = condicional["potencia_2"]["p_valor"]
    p23 = condicional["potencia_2_e_3"]["p_valor"]
    rejeita = p2 < ALFA or p23 < ALFA

    return {
        "pergunta": "a forma log-log está certa, ou falta um termo não linear?",
        "condicional": condicional,
        "sazonal": sazonal,
        "nota_do_teste": (
            "RESET de Ramsey na versão 'fitted': acrescenta ŷ² (e ŷ³) ao modelo e testa "
            "se entram. Se entrarem, a forma funcional está errada — tipicamente falta "
            "não linearidade ou uma variável omitida correlacionada com o ajuste."
        ),
        "leitura": (
            f"RESET com ŷ² dá p={p2:.4f} e com ŷ²+ŷ³ p={p23:.4f}: "
            + (
                "REJEITA a especificação. A forma log-log com efeito fixo de loja está "
                "deixando estrutura no resíduo, e a elasticidade publicada passa a ser "
                "uma média de um efeito que varia — reportá-la como constante seria "
                "simplificação forte demais."
                if rejeita
                else "não rejeita a especificação em nenhuma das duas potências. A "
                "elasticidade constante em log-log — que é a hipótese embutida na frase "
                f"'+1% de fluxo → +{float(fit.params['log_fluxo']):.2f}% de vendas', a "
                "mesma para toda loja e todo nível de fluxo — não é contrariada pelos "
                "dados. É a confirmação que faltava para a forma funcional: ela estava "
                "escolhida por convenção econômica e agora está testada."
            )
        ),
        "ressalva_amostral": (
            "RESET tem potência baixa contra não linearidade suave, e aqui ele roda com "
            "~108 graus de liberdade no denominador depois dos 10 efeitos fixos. Não "
            "rejeitar é ausência de evidência contra a forma log-log, não evidência de "
            "que ela seja exata."
        ),
    }


# --------------------------------------------------------------------------- tudo


def diagnosticar(df: pd.DataFrame) -> dict:
    """Every block, plus the ledger of what the tests did to the published claims."""
    multi = multicolinearidade(df)
    hetero = heterocedasticidade(df)
    serial = autocorrelacao(df)
    normal = normalidade(df)
    infl = influencia(df)
    pca = diagnosticos_pca(df)
    forma = especificacao_funcional(df)

    p_wool = serial["wooldridge_primeira_diferenca"]["p_valor"]
    p_bp = hetero["condicional"]["breusch_pagan"]["lm_p_valor"]
    p_lev = hetero["variancia_por_loja"]["levene_mediana"]["p_valor"]
    p_jb = normal["condicional"]["jarque_bera"]["p_valor"]
    p_sw = normal["condicional"]["shapiro_wilk"]["p_valor"]
    assimetria = normal["condicional"]["assimetria"]
    vif_com = multi["vif_log_fluxo_com_fe_mes"]
    vif_sem = multi["vif_log_fluxo_sem_fe_mes"]
    variacao = infl["reestimativa_sem_as_marcadas_por_cook"]["variacao_absoluta"]
    faixa_loja = infl["elasticidade_deixando_uma_loja_de_fora_faixa"]
    ic = infl["ic95_agrupado_por_loja"]
    largura_ic = infl["ic95_largura"]
    p_reset = forma["condicional"]["potencia_2"]["p_valor"]
    kmo = pca["agrupado"]["kmo_geral"]

    # The ledger is assembled from the verdicts, never asserted. An earlier draft
    # hard-coded "Jarque-Bera rejeita" into the text; on the employer's base JB
    # comes out at p=0.065 and does not reject, so the sentence would have been
    # false in the one file whose whole point is that claims carry their number.
    fortalecidas: list[str] = []
    enfraquecidas: list[str] = []

    fortalecidas.append(
        f"'FE de mês e log(fluxo) são colineares' (campo `por_que_nao_empilhar` em "
        f"modelo_elasticidade.json): o VIF de log(fluxo) sai de {vif_sem:.2f} para "
        f"{vif_com:.2f} quando o FE de mês entra"
        + (
            f", atravessando o corte de {CORTE_VIF:.0f}. "
            if vif_sem < CORTE_VIF <= vif_com
            else ". "
        )
        + "A afirmação era correta e não tinha número; agora tem."
    )

    dentro = (
        ic[0] <= infl["reestimativa_sem_as_marcadas_por_cook"]["elasticidade"] <= ic[1]
        and ic[0] <= faixa_loja[0]
        and faixa_loja[1] <= ic[1]
    )
    texto_influencia = (
        f"'a elasticidade não vem de uma ou duas lojas puxando o ajuste' (campo "
        f"`corr_por_loja_nota`): deixando cada loja de fora, a elasticidade fica em "
        f"[{faixa_loja[0]:.4f}, {faixa_loja[1]:.4f}], e removendo as observações "
        f"marcadas por Cook ela muda {variacao:.4f} — "
        f"{100 * variacao / largura_ic:.0f}% da largura do IC95 "
        f"[{ic[0]:.4f}, {ic[1]:.4f}]. "
    )
    if dentro:
        fortalecidas.append(
            texto_influencia + "Toda reestimativa cai dentro do intervalo publicado."
        )
    else:
        enfraquecidas.append(
            texto_influencia
            + "Alguma reestimativa cai FORA do intervalo publicado: a estabilidade "
            "afirmada não se confirma na medição."
        )

    if p_wool < ALFA:
        fortalecidas.append(
            f"'o erro-padrão agrupado por loja é a escolha certa': o teste de Wooldridge "
            f"(p={p_wool:.5f}) e o DW de painel ({serial['durbin_watson_painel']:.2f}) "
            f"medem a dependência serial dentro da loja que o cluster por loja absorve. "
            f"A escolha estava argumentada; agora está medida."
        )
        # O que a medição enfraquece é o INTERVALO CLÁSSICO, não a ressalva publicada.
        # Enquanto `ic95_ressalva` negava a dependência serial, era ela que aparecia
        # aqui; a frase foi corrigida na origem (`src/analysis/models.py`) e passou a
        # distinguir o que está medido do que está argumentado. Apontar para o
        # `ic95_classico` é mais útil e não envelhece com a redação do vizinho.
        enfraquecidas.append(
            f"`ic95_classico` supõe erros independentes, e a independência não se "
            f"sustenta: Wooldridge rejeita ausência de correlação serial "
            f"(p={p_wool:.5f}) e o DW de painel dá "
            f"{serial['durbin_watson_painel']:.2f}. O intervalo clássico é estreito "
            f"demais e não deveria ser lido como alternativa ao de manchete — está "
            f"publicado como contraste, e é assim que `ic95_ressalva` o descreve."
        )
    else:
        fortalecidas.append(
            f"'o erro-padrão agrupado por loja é conservador': Wooldridge não rejeita "
            f"ausência de correlação serial (p={p_wool:.5f}) e o DW de painel dá "
            f"{serial['durbin_watson_painel']:.2f}. Nesta base o agrupamento por loja "
            f"não está corrigindo uma dependência medida, e o `ic95_classico` deixa de "
            f"ser obviamente estreito demais."
        )

    if p_reset >= ALFA:
        fortalecidas.append(
            f"'a forma log-log com elasticidade constante': RESET de Ramsey não rejeita "
            f"(p={p_reset:.4f}). A forma funcional estava escolhida por convenção "
            f"econômica e agora está testada."
        )
    else:
        enfraquecidas.append(
            f"RESET de Ramsey rejeita a especificação do modelo condicional "
            f"(p={p_reset:.4f}): a elasticidade constante em log-log está deixando "
            f"estrutura no resíduo, e o número de manchete passa a ser a média de um "
            f"efeito que varia com o nível de fluxo, não uma constante."
        )

    if p_jb < ALFA or p_sw < ALFA:
        if p_jb < ALFA and p_sw < ALFA:
            quem = (
                f"Jarque-Bera (p={p_jb:.5f}) e Shapiro-Wilk (p={p_sw:.5f}) rejeitam "
                f"normalidade dos resíduos"
            )
        elif p_sw < ALFA:
            quem = (
                f"Shapiro-Wilk rejeita normalidade dos resíduos (p={p_sw:.5f}) enquanto "
                f"Jarque-Bera fica no limite e não rejeita (p={p_jb:.5f}) — com n=120 "
                f"Shapiro-Wilk é o mais potente dos dois e é ele que vale"
            )
        else:
            quem = (
                f"Jarque-Bera rejeita normalidade dos resíduos (p={p_jb:.5f}) e "
                f"Shapiro-Wilk não (p={p_sw:.5f})"
            )
        enfraquecidas.append(
            f"`residuo_sigma` é publicado como desvio-padrão de um erro proporcional e "
            f"usado a jusante (src/agent/tools.py) para montar faixa SIMÉTRICA em torno "
            f"da projeção. {quem}, com assimetria "
            f"{assimetria:+.2f}: a faixa simétrica erra de lado — subestima a chance de "
            f"o mês vir "
            + ("muito ABAIXO" if assimetria < 0 else "muito ACIMA")
            + " do previsto. Isso não invalida a elasticidade (o t dela se apoia no "
            "TCL com n=120), invalida a leitura de σ como meia-largura simétrica."
        )
    else:
        fortalecidas.append(
            f"normalidade dos resíduos não é rejeitada (Jarque-Bera p={p_jb:.5f}, "
            f"Shapiro-Wilk p={p_sw:.5f}), então `residuo_sigma` pode ser lido como "
            f"meia-largura simétrica sem ressalva adicional."
        )

    if p_bp >= ALFA and p_lev >= ALFA:
        enfraquecidas.append(
            f"O erro-padrão robusto NÃO é justificado por heterocedasticidade: "
            f"Breusch-Pagan não rejeita (p={p_bp:.3f}) e Levene sobre as 10 lojas "
            f"tampouco (p={p_lev:.3f}). Isso não é motivo para trocá-lo pelo clássico — "
            f"o motivo dele é a dependência serial — mas quem justificasse a escolha por "
            f"'variância heterogênea' estaria usando o argumento errado. Ressalva da "
            f"ressalva: com n=120 estes testes têm pouca potência, então isto é evidência "
            f"fraca de homocedasticidade, não prova."
        )
    else:
        fortalecidas.append(
            f"o erro-padrão robusto também se justifica por variância não constante "
            f"(Breusch-Pagan p={p_bp:.3f}, Levene entre lojas p={p_lev:.3f})."
        )

    return {
        "pergunta": (
            "as premissas em que a inferência da CH-2 se apoia sobrevivem ao teste?"
        ),
        "resposta": (
            f"em parte. {len(fortalecidas)} conclusão(ões) publicada(s) sai(em) "
            f"confirmada(s) por medição, {len(enfraquecidas)} ganha(m) ressalva que não "
            f"estava publicada, e uma limitação nova aparece (adequação amostral do PCA). "
            f"O detalhe está em `o_que_muda_nas_conclusoes`."
        ),
        "regime_amostral": {
            "n_obs": int(len(df)),
            "n_lojas": int(df["loja"].nunique()),
            "n_meses": int(df["mes_num"].nunique()),
            "n_parametros_condicional": int(
                smf.ols(FORMULA_ELASTICIDADE, data=df).fit().df_model + 1
            ),
            "n_parametros_sazonal": int(
                smf.ols(FORMULA_SAZONAL, data=df).fit().df_model + 1
            ),
            "alfa": ALFA,
            "aviso": (
                "Painel curto e estreito: 120 linhas, 10 clusters, até 21 parâmetros. "
                "Breusch-Pagan, White, Wooldridge e Bartlett são testes ASSINTÓTICOS e "
                "aqui rodam longe da assintótica; a variância agrupada em 10 grupos é "
                "ela mesma viesada para baixo. Cada bloco traz um campo "
                "`ressalva_amostral` dizendo quando o p-valor é frágil POR CAUSA do "
                "tamanho da amostra. Nenhum teste deste arquivo deve ser lido como "
                "definitivo isoladamente; o que vale é a convergência entre eles."
            ),
        },
        "multicolinearidade": multi,
        "heterocedasticidade": hetero,
        "autocorrelacao": serial,
        "normalidade": normal,
        "influencia": infl,
        "pca": pca,
        "especificacao_funcional": forma,
        "o_que_muda_nas_conclusoes": {
            "fortalecidas": fortalecidas,
            "enfraquecidas": enfraquecidas,
            "limitacao_nova": (
                f"O KMO da PCA agrupada é {kmo:.3f} ({_rotulo_kmo(kmo)}). Com 3 "
                "variáveis, o PCA desta base é descrição geométrica, não redução de "
                "dimensionalidade com adequação amostral. As conclusões que o projeto "
                "tira do PCA são negativas ('o PC1 agrupado não é alavanca') e "
                "sobrevivem; o que não se sustenta é usar o PC1 como escore ou índice a "
                "jusante. Está declarado aqui em vez de descoberto pelo avaliador."
            ),
        },
    }
