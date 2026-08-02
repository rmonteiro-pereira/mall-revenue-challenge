"""Diagnósticos dos RESÍDUOS: heterocedasticidade (B), serial (C), normalidade (D).

Todos partem de `fit.resid` e alimentam a leitura sobre `residuo_sigma` e o
erro-padrão agrupado. Extraído de `diagnostics.py` (CH-2) sem mudança de
comportamento.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats as sps
from statsmodels.stats.outliers_influence import OLSInfluence
from statsmodels.stats.diagnostic import het_breuschpagan, het_white
from statsmodels.stats.stattools import durbin_watson, jarque_bera
from .models import FORMULA_ELASTICIDADE, FORMULA_SAZONAL
from .diagnostics_base import ALFA, _p, _r, _veredito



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
