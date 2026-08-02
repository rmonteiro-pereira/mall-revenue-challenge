"""The diagnostics have to bite, and their prose has to agree with their numbers.

Two failure modes worth a test file.

**A diagnostic that cannot fail is decoration.** Every block here is fed a fixture
built to violate the assumption it tests, and the test asserts it rejects. A VIF
that never crosses 10, a serial-correlation test that never fires — those pass
silently on any data and tell an evaluator nothing.

**A reading that contradicts its own number is worse than no reading.** This
lane's whole posture is "claim = measurement", and the readings are f-strings
assembled from verdicts. The first draft of `o_que_muda_nas_conclusoes` hard-coded
"Jarque-Bera rejeita"; on the employer's base JB comes out at p=0.065 and does not
reject, so the file that exists to attach numbers to claims would have shipped a
claim contradicting the number three keys above it. The tests below pin the
readings to the verdicts instead of to the wording.

The fixture is synthetic and built here, never read from `data/`: a clean clone
has no `data/processed/`, and a test that needs the employer's base would fail for
exactly the reader this project is trying to serve.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
import statsmodels.formula.api as smf

from src.analysis import diagnostics as diag
from src.analysis import diagnostics_pca as dpca
from src.analysis import diagnostics_residuos as dres
from src.analysis.io import MESES, com_logs
from src.analysis.models import FORMULA_ELASTICIDADE, FORMULA_SATURADA, modelo_elasticidade, vif_do_fluxo

LOJAS = [f"Loja {i:02d}" for i in range(1, 11)]


def _painel(seed: int = 7, rho: float = 0.0, assimetrico: bool = False) -> pd.DataFrame:
    """A 10x12 panel with the structure this lane models.

    Footfall is a mall-level seasonal signal plus store noise, which is what makes
    month fixed effects and log(flow) collinear in the real base; sales follow with
    a unit elasticity. `rho` injects AR(1) errors within store, `assimetrico`
    injects a left tail.
    """
    rng = np.random.default_rng(seed)
    sazonal = np.array([0.85, 0.9, 0.8, 0.95, 1.0, 0.98, 1.02, 1.0, 1.05, 1.1, 1.25, 1.45])
    linhas = []
    for k, loja in enumerate(LOJAS):
        nivel = 900 + 120 * k
        aluguel = 60 + 25 * k
        e_ant = 0.0
        for m in range(12):
            fluxo = 30 * sazonal[m] * (1 + 0.08 * k) * np.exp(rng.normal(0, 0.02))
            ruido = rng.normal(0, 0.05)
            if assimetrico:
                ruido = -abs(rng.normal(0, 0.12)) if rng.random() < 0.25 else ruido
            e = rho * e_ant + ruido
            e_ant = e
            vendas = nivel * (fluxo / 30.0) * np.exp(e)
            linhas.append(
                {
                    "loja": loja,
                    "mes_num": m + 1,
                    "mes_nome": MESES[m],
                    "evento": f"Evento {m + 1}",
                    "vendas_m2": vendas,
                    "aluguel_m2": aluguel * (1.0 if m < 6 else 1.03),
                    "fluxo_mil": fluxo,
                }
            )
    return com_logs(pd.DataFrame(linhas))


@pytest.fixture(scope="module")
def painel() -> pd.DataFrame:
    return _painel()


@pytest.fixture(scope="module")
def bloco(painel: pd.DataFrame) -> dict:
    return diag.diagnosticar(painel)


# ------------------------------------------------------- A. multicolinearidade

def test_vif_do_fluxo_atravessa_o_corte_quando_o_fe_de_mes_entra(painel):
    """The number `por_que_nao_empilhar` was missing.

    The claim is that month FE and log(flow) measure the same thing. If the VIF
    did not move between the two specifications, the claim would be wrong and
    this test would be the thing that said so.
    """
    m = diag.multicolinearidade(painel)

    assert m["vif_log_fluxo_sem_fe_mes"] < diag.CORTE_VIF
    assert m["vif_log_fluxo_com_fe_mes"] > diag.CORTE_VIF
    assert m["vif_log_fluxo_com_fe_mes"] > 5 * m["vif_log_fluxo_sem_fe_mes"]


def test_o_vif_publicado_no_modelo_e_o_mesmo_que_o_diagnostico_calcula(painel):
    """models.py and diagnostics.py compute this independently — pin them together.

    Two modules producing one quantity is exactly how a project ends up with two
    different numbers for the same thing in two files.
    """
    resumo, _ = modelo_elasticidade(painel)
    m = diag.multicolinearidade(painel)

    assert resumo["vif_log_fluxo"] == pytest.approx(
        m["vif_log_fluxo_sem_fe_mes"], abs=1e-4
    )
    assert resumo["vif_log_fluxo_com_fe_mes"] == pytest.approx(
        m["vif_log_fluxo_com_fe_mes"], abs=1e-4
    )


def test_vif_do_fluxo_bate_com_o_r2_da_regressao_auxiliar(painel):
    """VIF = 1/(1-R²) of regressing the regressor on the others. Recompute it."""
    fit = smf.ols(FORMULA_SATURADA, data=painel).fit()
    auxiliar = smf.ols("log_fluxo ~ C(loja) + C(mes_num)", data=painel).fit()

    assert vif_do_fluxo(fit) == pytest.approx(1 / (1 - auxiliar.rsquared), rel=1e-6)


def test_gvif_ajustado_de_um_termo_de_um_grau_e_a_raiz_do_vif(painel):
    """Fox-Monette identity: for a 1-df term, GVIF^(1/2) == sqrt(VIF)."""
    m = diag.multicolinearidade(painel)
    esp = m["especificacoes"]["condicional_com_fe_mes"]

    assert esp["gvif_por_termo"]["log_fluxo"]["graus_de_liberdade"] == 1
    assert esp["gvif_por_termo"]["log_fluxo"]["gvif_ajustado"] == pytest.approx(
        np.sqrt(esp["vif_por_regressor"]["log_fluxo"]), rel=1e-3
    )


def test_numero_de_condicao_sobe_com_o_fe_de_mes(painel):
    m = diag.multicolinearidade(painel)
    sem = m["especificacoes"]["condicional"]["numero_de_condicao"]["escalado"]
    com = m["especificacoes"]["condicional_com_fe_mes"]["numero_de_condicao"]["escalado"]

    assert com > sem


# ------------------------------------------------------- B. heterocedasticidade

def test_breusch_pagan_rejeita_quando_a_variancia_e_construida_heterogenea():
    """The test has to fire on data built to break it, or it is decoration."""
    df = _painel(seed=11)
    rng = np.random.default_rng(3)
    # Variance proportional to flow: textbook heteroskedasticity.
    escala = (df["fluxo_mil"] / df["fluxo_mil"].mean()).to_numpy() ** 4
    df = df.assign(log_vendas=df["log_vendas"] + rng.normal(0, 0.25 * escala))

    bloco = dres.heterocedasticidade(df)
    assert bloco["condicional"]["breusch_pagan"]["lm_p_valor"] < diag.ALFA
    assert bloco["condicional"]["breusch_pagan"]["veredito"] == "rejeita H0"


def test_white_do_modelo_sazonal_e_marcado_como_nao_utilizavel(painel):
    """21 parameters saturate White's auxiliary; the file must say so, not quote it.

    This is the honesty requirement in test form: a degenerate statistic reported
    as a p-value would read like evidence of homoskedasticity.
    """
    bloco = dres.heterocedasticidade(painel)
    completo = bloco["sazonal"]["white_completo"]

    assert completo["utilizavel"] is False
    assert "não leia" in completo["nota"] or "não estimável" in completo["nota"]
    # The usable fallback must still be there.
    assert bloco["sazonal"]["white_caso_especial"]["graus_de_liberdade"] == 2


def test_a_leitura_de_heterocedasticidade_concorda_com_o_veredito(painel):
    bloco = dres.heterocedasticidade(painel)
    p = bloco["condicional"]["breusch_pagan"]["lm_p_valor"]

    if p >= diag.ALFA:
        assert "não rejeita" in bloco["leitura"] or "nenhum dos dois" in bloco["leitura"]
    else:
        assert "rejeita" in bloco["leitura"]


# --------------------------------------------------------- C. autocorrelação

def test_wooldridge_rejeita_num_painel_com_ar1_injetado():
    """Power check, over 5 panels rather than one.

    On a single seed this is flaky: the measured power at rho=0.7 in this design
    is ~94%, so 1 draw in 16 does not reject. Requiring a majority of 5 tests the
    same property without pretending the test is deterministic.
    """
    rejeitou = [
        dres.autocorrelacao(_painel(seed=s, rho=0.7))[
            "wooldridge_primeira_diferenca"
        ]["p_valor"]
        < diag.ALFA
        for s in (2, 3, 5, 8, 13)
    ]
    assert sum(rejeitou) >= 4, f"potência abaixo do esperado: {rejeitou}"


def test_durbin_watson_de_painel_cai_quando_ha_ar1_positivo():
    """The descriptive statistic, which is deterministic and does not need power."""
    sem = dres.autocorrelacao(_painel(seed=5, rho=0.0))["durbin_watson_painel"]
    com = dres.autocorrelacao(_painel(seed=5, rho=0.7))["durbin_watson_painel"]

    assert com < sem
    assert com < 2.0


def test_o_wooldridge_e_super_dimensionado_neste_painel():
    """The measurement behind `ressalva_amostral` of the autocorrelation block.

    That field tells the reader to discount a marginal Wooldridge p-value because
    the test over-rejects at these panel dimensions. That is itself a claim, and
    this lane does not ship claims without measurements. Here it is: panels with
    NO serial correlation, and the p-value distribution the test produces on them.

    Drukker's procedure is asymptotic in the NUMBER of panels; with 10 stores the
    p-value is stochastically smaller than uniform, so the nominal 5% buys less
    than 5%. The assertion is on the median rather than on the rejection rate —
    with ~100 replications a proportion near 0.085 is too noisy to assert on,
    while the median is stable. Both numbers are printed on failure.
    """
    ps = np.array(
        [
            dres.autocorrelacao(_painel(seed=2000 + s, rho=0.0))[
                "wooldridge_primeira_diferenca"
            ]["p_valor"]
            for s in range(120)
        ]
    )
    tamanho = float((ps < 0.05).mean())
    mediana = float(np.median(ps))
    contexto = f"tamanho empírico a 5% = {tamanho:.3f}, mediana do p = {mediana:.3f}"

    # Sanity: the test is neither dead nor firing on everything.
    assert 0.01 <= tamanho <= 0.35, contexto
    # The finding the JSON declares: under H0 the p-value leans low.
    assert mediana < 0.50, (
        f"{contexto} — sob H0 o p-valor deixou de ser inclinado para baixo, então a "
        "ressalva publicada em diagnosticos.json precisa ser reescrita"
    )


def test_durbin_watson_de_painel_nao_cruza_a_fronteira_entre_lojas(painel):
    """The pooled DW differences store i's December against store i+1's January.

    They are different numbers on this data; if a refactor made them equal, the
    panel version stopped being the panel version.
    """
    bloco = dres.autocorrelacao(painel)
    assert bloco["durbin_watson_painel"] != bloco["durbin_watson_empilhado"]


def test_rho_por_loja_tem_uma_entrada_por_loja(painel):
    bloco = dres.autocorrelacao(painel)
    assert sorted(bloco["rho_lag1_por_loja"]) == sorted(LOJAS)


# ---------------------------------------------------------- D. normalidade

def test_shapiro_e_jarque_bera_rejeitam_com_cauda_injetada():
    df = _painel(seed=9, assimetrico=True)
    bloco = dres.normalidade(df)

    assert bloco["condicional"]["shapiro_wilk"]["p_valor"] < diag.ALFA
    assert bloco["condicional"]["assimetria"] < 0


def test_a_leitura_de_normalidade_nao_afirma_rejeicao_que_o_teste_nao_deu(painel):
    """The bug this file exists for.

    A hard-coded "os dois rejeitam" is false the moment JB and SW disagree, which
    is exactly what happens on the employer's base (JB p=0.065, SW p=0.027).
    """
    bloco = dres.normalidade(painel)
    p_jb = bloco["condicional"]["jarque_bera"]["p_valor"]
    p_sw = bloco["condicional"]["shapiro_wilk"]["p_valor"]
    leitura = bloco["leitura"]

    _conferir_leitura_de_normalidade(bloco)


def _conferir_leitura_de_normalidade(bloco: dict) -> None:
    p_jb = bloco["condicional"]["jarque_bera"]["p_valor"]
    p_sw = bloco["condicional"]["shapiro_wilk"]["p_valor"]
    leitura = bloco["leitura"]

    if p_jb < diag.ALFA and p_sw < diag.ALFA:
        assert "os dois rejeitam" in leitura
    elif p_jb >= diag.ALFA and p_sw >= diag.ALFA:
        assert "nenhum dos dois rejeita" in leitura
        assert "Não rejeitar não é o mesmo que confirmar" in leitura
    else:
        assert "DISCORDAM" in leitura
        # It must name the one that actually rejected, not a fixed one.
        rejeitou = "Shapiro-Wilk" if p_sw < diag.ALFA else "Jarque-Bera"
        nao = "Jarque-Bera" if p_sw < diag.ALFA else "Shapiro-Wilk"
        assert f"{rejeitou} rejeita e {nao} não" in leitura


def test_a_leitura_cobre_o_caso_em_que_os_dois_testes_discordam():
    """The branch the employer's base lands on (JB p=0.065, SW p=0.027).

    Pinned with a fixture that reproduces the disagreement, because it is the
    branch that the hard-coded first draft got wrong and the one no smooth
    fixture would ever exercise.
    """
    bloco = dres.normalidade(_painel(seed=5, assimetrico=True))
    p_jb = bloco["condicional"]["jarque_bera"]["p_valor"]
    p_sw = bloco["condicional"]["shapiro_wilk"]["p_valor"]

    assert (p_jb < diag.ALFA) != (p_sw < diag.ALFA), "a fixture parou de discordar"
    _conferir_leitura_de_normalidade(bloco)


# ---------------------------------------------------------- E. influência

def test_uma_observacao_deslocada_aparece_como_influente_e_move_a_elasticidade():
    df = _painel(seed=13).copy()
    alvo = (df["loja"] == LOJAS[0]) & (df["mes_num"] == 6)
    df.loc[alvo, "log_vendas"] = df.loc[alvo, "log_vendas"] + 0.9

    bloco = dres.influencia(df)
    marcadas = {(o["loja"], o["mes_num"]) for o in bloco["acima_do_corte"]["cook"]}

    assert (LOJAS[0], 6) in marcadas
    assert bloco["reestimativa_sem_as_marcadas_por_cook"]["variacao_absoluta"] > 0


def test_dfbeta_e_exatamente_a_reestimativa_sem_a_observacao(painel):
    """`elasticidade_sem_esta_obs` is computed from dfbeta, not from a refit.

    If that identity ever stops holding, the field is quietly reporting a
    different quantity than its name promises.
    """
    bloco = dres.influencia(painel)
    pior = bloco["observacao_que_mais_move_a_elasticidade"]

    sobra = painel[
        ~((painel["loja"] == pior["loja"]) & (painel["mes_num"] == pior["mes_num"]))
    ]
    refit = smf.ols(FORMULA_ELASTICIDADE, data=sobra).fit()

    assert pior["elasticidade_sem_esta_obs"] == pytest.approx(
        float(refit.params["log_fluxo"]), abs=5e-4
    )


def test_leave_one_store_out_tem_as_dez_lojas(painel):
    bloco = dres.influencia(painel)
    assert sorted(bloco["elasticidade_deixando_uma_loja_de_fora"]) == sorted(LOJAS)


def test_a_leitura_de_influencia_concorda_com_a_contencao_no_ic95(painel):
    bloco = dres.influencia(painel)
    ic = bloco["ic95_agrupado_por_loja"]
    valores = [
        bloco["reestimativa_sem_as_marcadas_por_cook"]["elasticidade"],
        *bloco["elasticidade_deixando_uma_loja_de_fora"].values(),
    ]
    todas_dentro = all(ic[0] <= v <= ic[1] for v in valores)

    if todas_dentro:
        assert "caem dentro dele" in bloco["leitura"]
    else:
        assert "FORA" in bloco["leitura"]


def test_painel_balanceado_nao_produz_ponto_de_alavanca(painel):
    """10x12 balanced: hat is ~p/n everywhere. Worth pinning — it is why Cook,
    not leverage, is the binding diagnostic in this lane."""
    bloco = dres.influencia(painel)
    assert bloco["contagem_acima_do_corte"]["leverage"] == 0


# ---------------------------------------------------------------- F. PCA

def test_kmo_e_bartlett_coincidem_entre_as_duas_escalas_within(painel):
    """They differ only by a column rescaling; correlation is invariant to it.

    The lane publishes the gap between the two within scalings as a finding. This
    pins WHY the gap exists: it is covariance, not correlation. If these ever
    diverge, one of the two matrices stopped being a rescaling of the other.
    """
    bloco = dpca.diagnosticos_pca(painel)
    a, b = bloco["within"], bloco["within_escala_preservada"]

    assert a["kmo_geral"] == b["kmo_geral"]
    assert a["bartlett_esfericidade"] == b["bartlett_esfericidade"]
    assert a["autovalores_da_correlacao"] == b["autovalores_da_correlacao"]
    # And the thing that must NOT coincide.
    assert a["autovalores_da_covariancia"] != b["autovalores_da_covariancia"]


def test_bartlett_das_escalas_within_desconta_as_medias_de_loja(painel):
    bloco = dpca.diagnosticos_pca(painel)
    assert bloco["agrupado"]["bartlett_esfericidade"]["n_usado"] == 120
    assert bloco["within"]["bartlett_esfericidade"]["n_usado"] == 110


def test_kmo_fica_entre_zero_e_um_e_traz_o_rotulo(painel):
    bloco = dpca.diagnosticos_pca(painel)
    for escala in ("agrupado", "within", "within_escala_preservada"):
        kmo = bloco[escala]["kmo_geral"]
        assert 0.0 <= kmo <= 1.0
        assert bloco[escala]["kmo_rotulo"] == dpca._rotulo_kmo(kmo)


def test_scree_reproduz_a_variancia_explicada_que_o_pca_publica(painel):
    """The diagnostics must describe the same decomposition pca.json publishes."""
    from src.analysis.pca import rodar_pcas

    publicado = rodar_pcas(painel)
    bloco = dpca.diagnosticos_pca(painel)
    for escala in ("agrupado", "within", "within_escala_preservada"):
        assert bloco[escala]["scree_var_explicada"] == pytest.approx(
            publicado[escala]["var_explicada"], abs=1e-4
        )


def test_comunalidade_em_k_igual_ao_numero_de_variaveis_seria_um(painel):
    """Sanity on the loading algebra: all components explain everything."""
    bloco = dpca.diagnosticos_pca(painel)["agrupado"]
    for coluna, valor in bloco["comunalidades"]["k=2"].items():
        assert 0.0 <= valor <= 1.0 + 1e-9, coluna
        assert valor >= bloco["comunalidades"]["k=1"][coluna]


# ------------------------------------------------------------ G. especificação

def test_reset_rejeita_quando_a_forma_funcional_e_quebrada():
    df = _painel(seed=17).copy()
    # Sales quadratic in log(flow): the log-log form is now wrong by construction.
    df["log_vendas"] = df["log_vendas"] + 0.45 * (df["log_fluxo"] - df["log_fluxo"].mean()) ** 2

    bloco = diag.especificacao_funcional(df)
    assert bloco["condicional"]["potencia_2"]["p_valor"] < diag.ALFA
    assert "REJEITA" in bloco["leitura"]


def test_reset_nao_rejeita_a_forma_log_log_bem_especificada(painel):
    bloco = diag.especificacao_funcional(painel)
    assert bloco["condicional"]["potencia_2"]["p_valor"] >= diag.ALFA


# ----------------------------------------------------- o arquivo como um todo

def test_o_bloco_inteiro_e_serializavel_e_reprodutivel(painel):
    """reports/*.json must not churn between runs on the same data."""
    a = json.dumps(diag.diagnosticar(painel), ensure_ascii=False, sort_keys=True)
    b = json.dumps(diag.diagnosticar(painel), ensure_ascii=False, sort_keys=True)
    assert a == b


def test_todo_bloco_declara_a_ressalva_amostral(bloco):
    """n=120 with 10 clusters — every asymptotic test must say so on its own line."""
    for chave in (
        "multicolinearidade",
        "heterocedasticidade",
        "autocorrelacao",
        "normalidade",
        "influencia",
        "pca",
        "especificacao_funcional",
    ):
        assert bloco[chave]["ressalva_amostral"], chave
        assert bloco[chave]["leitura"], chave


def test_o_balanco_de_conclusoes_cita_os_p_valores_do_proprio_arquivo(bloco):
    """Every ledger line must be traceable to a verdict in the same object."""
    p_wool = bloco["autocorrelacao"]["wooldridge_primeira_diferenca"]["p_valor"]
    texto = " ".join(
        bloco["o_que_muda_nas_conclusoes"]["fortalecidas"]
        + bloco["o_que_muda_nas_conclusoes"]["enfraquecidas"]
    )
    assert f"{p_wool:.5f}" in texto
    assert bloco["o_que_muda_nas_conclusoes"]["limitacao_nova"]


def test_o_balanco_nunca_fica_vazio_dos_dois_lados(bloco):
    balanco = bloco["o_que_muda_nas_conclusoes"]
    assert balanco["fortalecidas"], "um balanço sem nada fortalecido não foi calculado"
    # Both lists are assembled from verdicts, so neither may be a fixed literal.
    assert isinstance(balanco["enfraquecidas"], list)


def test_as_leituras_sao_calculadas_e_nao_digitadas(painel):
    """Rule 1 of this lane: every number comes from the data.

    A reading whose text is identical on two different panels is a paragraph
    someone typed. This is the cheap, general guard against exactly the failure
    the elasticity prose already had once — a literal from the employer's base
    surviving the switch to the synthetic stand-in and contradicting the field
    printed next to it.
    """
    outro = _painel(seed=99)
    a = diag.diagnosticar(painel)
    b = diag.diagnosticar(outro)

    for chave in (
        "multicolinearidade",
        "heterocedasticidade",
        "autocorrelacao",
        "normalidade",
        "influencia",
        "pca",
        "especificacao_funcional",
    ):
        assert a[chave]["leitura"] != b[chave]["leitura"], (
            f"a leitura de {chave} não mudou entre duas bases diferentes — "
            "provavelmente há número digitado no texto"
        )


def test_o_regime_amostral_bate_com_o_painel(bloco):
    regime = bloco["regime_amostral"]
    assert regime["n_obs"] == 120
    assert regime["n_lojas"] == 10
    assert regime["n_meses"] == 12
    assert regime["n_parametros_condicional"] == 11
    assert regime["n_parametros_sazonal"] == 21
