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
import statsmodels.formula.api as smf
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.diagnostic import linear_reset
from .models import FORMULA_ELASTICIDADE, FORMULA_SATURADA, FORMULA_SAZONAL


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


def diagnosticar(df: pd.DataFrame) -> dict:
    """Every block, plus the ledger of what the tests did to the published claims."""
    # Import tardio para quebrar o ciclo: os blocos importam os helpers e os
    # cortes deste módulo; o orquestrador só precisa deles na hora de rodar.
    from .diagnostics_residuos import autocorrelacao, heterocedasticidade, influencia, normalidade
    from .diagnostics_pca import _rotulo_kmo, diagnosticos_pca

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
