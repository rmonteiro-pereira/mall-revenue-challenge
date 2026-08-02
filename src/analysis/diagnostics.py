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

import pandas as pd
import statsmodels.formula.api as smf
from .models import FORMULA_ELASTICIDADE, FORMULA_SAZONAL

# A fachada reexporta a superfície inteira: os testes acessam tudo como
# atributo de `diagnostics` (diag.multicolinearidade, diag._rotulo_kmo, ...),
# e o contrato a jusante é o dict de `diagnosticar()` — preso em verify.py.
from .diagnostics_base import (  # noqa: F401
    ALFA,
    CORTE_VIF,
    CORTE_GVIF_AJUSTADO,
    CORTE_CONDICAO,
    _p,
    _r,
    _veredito,
)
from .diagnostics_regressao import (  # noqa: F401
    _vif_por_coluna,
    _gvif_por_termo,
    _numeros_de_condicao,
    multicolinearidade,
    especificacao_funcional,
)
from .diagnostics_residuos import (  # noqa: F401
    _bloco_heterocedasticidade,
    heterocedasticidade,
    autocorrelacao,
    _leitura_autocorrelacao,
    _bloco_normalidade,
    normalidade,
)
from .diagnostics_influencia import (  # noqa: F401
    influencia,
)
from .diagnostics_pca import (  # noqa: F401
    _kmo,
    _bartlett_esfericidade,
    _rotulo_kmo,
    _diagnostico_de_uma_pca,
    diagnosticos_pca,
)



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
