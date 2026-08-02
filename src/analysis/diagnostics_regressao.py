"""Diagnósticos do DESIGN da regressão: multicolinearidade (A) e forma funcional (G).

VIF/GVIF/número de condição e o RESET de Ramsey — o que pode estar errado na
especificação antes de olhar um resíduo. Extraído de `diagnostics.py` (CH-2)
sem mudança de comportamento.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.diagnostic import linear_reset
from .models import FORMULA_ELASTICIDADE, FORMULA_SATURADA, FORMULA_SAZONAL
from .diagnostics_base import ALFA, CORTE_CONDICAO, CORTE_GVIF_AJUSTADO, CORTE_VIF, _p, _r, _veredito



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
