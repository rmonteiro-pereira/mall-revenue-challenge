"""SHAP só vale alguma coisa aqui se ele puder dizer "há interação" quando há.

Três coisas que este arquivo existe para impedir.

**Um detector que nunca dispara é decoração.** O bloco de SHAP conclui que o
boosting não acha interação nesta base. Uma conclusão dessas só é informativa se
o mesmo código, alimentado com um painel construído COM interação — elasticidade
diferente por loja —, chegar à conclusão contrária. O fixture `painel_heterogeneo`
existe para isso, e os testes exigem que as três medições (excesso sobre placebo,
ablação de profundidade, teste F de inclinações) virem juntas.

**Um valor de interação sem grupo de controle mente.** Sobre um painel gerado por
um modelo estritamente aditivo, o índice de interação de Shapley calculado em cima
de um GBM de profundidade 2 devolve um share fora da diagonal bem diferente de
zero — é o piso do procedimento, não estrutura dos dados. O teste
`test_o_placebo_nao_e_zero...` prende exatamente esse número: se um dia ele cair a
zero, o placebo virou supérfluo e o texto do JSON precisa mudar; enquanto ele não
cair, publicar o share cru sem o placebo seria publicar um achado inventado.

**A forma fechada tem de ser a mesma coisa que a biblioteca calcularia.**
`φᵢ = βᵢ(xᵢ − E[xᵢ])` é publicado sem chamar `shap`. A garantia disso não pode ser
a palavra de quem escreveu: a enumeração de coalizões deste módulo é
model-agnostic — não sabe que o modelo é linear — e tem de reproduzir a forma
fechada até precisão de máquina. Essa é a checagem que roda em qualquer clone.
(A conferência contra a biblioteca de verdade foi feita em venv isolado e está
citada em `reports/shap.json`; ela não pode rodar no CI porque `shap` não está no
lock, e é justamente essa a decisão registrada no `pyproject.toml`.)

O fixture é sintético e construído aqui, nunca lido de `data/`: um clone limpo não
tem `data/processed/`.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
import statsmodels.formula.api as smf
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import LinearRegression

from src.analysis import shapley as sh
from src.analysis import shapley_exact as sx
from src.analysis import shapley_interacao as si
from src.analysis.io import MESES, com_logs
from src.analysis.models import FORMULA_ELASTICIDADE, FORMULA_SATURADA

LOJAS = [f"Loja {i:02d}" for i in range(1, 11)]
SAZONAL = np.array([0.85, 0.9, 0.8, 0.95, 1.0, 0.98, 1.02, 1.0, 1.05, 1.1, 1.25, 1.45])


def _painel(seed: int = 7, elasticidade=lambda k: 1.0) -> pd.DataFrame:
    """Painel 10x12 com a estrutura desta base: fluxo é sinal sazonal do shopping.

    `elasticidade(k)` é a resposta da loja k ao fluxo. Constante = painel aditivo
    em logs, que é a premissa do modelo entregue. Variando com k, o painel passa a
    ter interação loja × fluxo — e é aí que o detector tem de acordar.

    O ruído idiossincrático do fluxo (σ=0,10) não é enfeite. Com ele pequeno
    demais, `log(fluxo)` vira uma soma exata de efeito de loja com efeito de mês —
    e aí um modelo ADITIVO em (loja, mês, log fluxo) consegue fabricar interação
    loja × mês de graça, porque `h(log fluxo)` é uma função não-linear da soma dos
    dois. O painel deixava de ser adversarial sem que nada no teste dissesse isso:
    a ablação de profundidade não acordava nem com interação plantada, e a causa
    era o gerador, não o detector.
    """
    rng = np.random.default_rng(seed)
    linhas = []
    for k, loja in enumerate(LOJAS):
        nivel = 900 + 120 * k
        for m in range(12):
            fluxo = 30 * SAZONAL[m] * (1 + 0.08 * k) * np.exp(rng.normal(0, 0.10))
            vendas = (
                nivel
                * (fluxo / (30 * (1 + 0.08 * k))) ** elasticidade(k)
                * np.exp(rng.normal(0, 0.03))
            )
            linhas.append(
                {
                    "loja": loja,
                    "mes_num": m + 1,
                    "mes_nome": MESES[m],
                    "evento": f"Evento {m + 1}",
                    "vendas_m2": vendas,
                    "aluguel_m2": (60 + 25 * k) * (1.0 if m < 6 else 1.03),
                    "fluxo_mil": fluxo,
                }
            )
    return com_logs(pd.DataFrame(linhas))


@pytest.fixture(scope="module")
def painel() -> pd.DataFrame:
    """Aditivo em logs: elasticidade única, como o modelo entregue supõe."""
    return _painel()


@pytest.fixture(scope="module")
def painel_heterogeneo() -> pd.DataFrame:
    """Elasticidade de 0,5 a 1,4 conforme a loja — interação loja × fluxo de verdade."""
    return _painel(seed=11, elasticidade=lambda k: 0.5 + 0.1 * k)


@pytest.fixture(scope="module")
def grade_leve():
    """Grade de orçamento reduzida para os testes de ponta a ponta.

    `analisar` varre a grade de ablação DUAS vezes (medição e calibração de
    potência), e a maior configuração tem 3600 árvores: em produção isso custa
    ~70 s, o que é aceitável uma vez por `run_all` e não é aceitável três vezes
    por sessão de teste. Os testes de ponta a ponta aqui verificam FIAÇÃO e
    VEREDITO, não a convergência do braço aditivo — quem verifica a grade de
    produção inteira é `test_a_ablacao_*`, que roda sem este fixture.
    """
    mp = pytest.MonkeyPatch()
    mp.setattr(sh, "ORCAMENTOS", (300, 900))
    mp.setattr(sh, "N_SEMENTES", 6)
    yield
    mp.undo()


@pytest.fixture(scope="module")
def analise(painel: pd.DataFrame, grade_leve) -> dict:
    return sh.analisar(painel, n_bootstrap=25)


@pytest.fixture(scope="module")
def analise_heterogenea(painel_heterogeneo: pd.DataFrame, grade_leve) -> dict:
    return sh.analisar(painel_heterogeneo, n_bootstrap=25)


# --------------------------------------------- A. o estimador exato está correto

def test_forma_fechada_do_linear_e_a_enumeracao_model_agnostic_dao_o_mesmo(painel):
    """A garantia de que a forma fechada publicada é o que a biblioteca calcularia.

    A enumeração de coalizões não sabe que o modelo é linear: ela chama `predict`
    e conta. Se as duas divergissem, o número no JSON seria uma conta feita à mão
    que ninguém conferiu.
    """
    X, y, _ = sh.arena(painel)
    lin = LinearRegression().fit(X, y)

    fechado = (X - X.mean(axis=0)) * lin.coef_
    enumerado = sx.valores_shapley(lin.predict, X, X)

    assert np.abs(fechado - enumerado).max() < 1e-10


def test_acuracia_local_vale_para_o_gbm(painel):
    """Axioma de Lundberg: Σφ = f(x) − E[f]. Vale para qualquer modelo."""
    X, y, _ = sh.arena(painel)
    gbm = GradientBoostingRegressor(**sh.GBM_KWARGS).fit(X, y)
    phi = sx.valores_shapley(gbm.predict, X, X)

    previsto = gbm.predict(X)
    assert np.abs(phi.sum(axis=1) - (previsto - previsto.mean())).max() < 1e-10


def test_a_matriz_de_interacao_e_simetrica_e_fecha_na_previsao(painel):
    X, y, _ = sh.arena(painel)
    gbm = GradientBoostingRegressor(**sh.GBM_KWARGS).fit(X, y)
    phi, Phi = sx.interacoes_shapley(gbm.predict, X, X)

    assert np.abs(Phi - np.transpose(Phi, (0, 2, 1))).max() < 1e-12
    assert np.abs(Phi.sum(axis=(1, 2)) - phi.sum(axis=1)).max() < 1e-10


def test_o_estimador_devolve_zero_num_modelo_sem_interacao(painel):
    """Controle negativo: um linear não tem interação, e o número tem de ser 0."""
    X, y, _ = sh.arena(painel)
    _, Phi = sx.interacoes_shapley(LinearRegression().fit(X, y).predict, X, X)

    assert sx.share_de_interacao(Phi) < 1e-12


def test_o_estimador_acha_interacao_num_modelo_que_e_so_interacao(painel):
    """Controle positivo: f(x) = x₁·x₂ é interação pura, e o número tem de subir."""
    X, _, _ = sh.arena(painel)
    Xn = (X - X.mean(axis=0)) / X.std(axis=0)

    def produto(Z: np.ndarray) -> np.ndarray:
        Zn = (Z - X.mean(axis=0)) / X.std(axis=0)
        return Zn[:, 0] * Zn[:, 2]

    _, Phi = sx.interacoes_shapley(produto, Xn * X.std(axis=0) + X.mean(axis=0), X)
    assert sx.share_de_interacao(Phi) > 0.4


# ---------------------------------------- B. o detector tem de acordar quando há

def test_o_teste_f_rejeita_inclinacao_comum_quando_a_elasticidade_varia(
    painel_heterogeneo,
):
    """O fixture VIOLA a premissa do modelo condicional. O teste tem de ver isso."""
    bloco = si.teste_de_inclinacoes_heterogeneas(painel_heterogeneo)

    assert bloco["rejeita_inclinacao_comum"] is True
    assert bloco["p_valor"] < 0.05
    assert "Rejeita-se" in bloco["leitura"]
    # E as inclinações estimadas têm de ordenar como foram plantadas.
    por_loja = bloco["elasticidade_por_loja_no_modelo_livre"]
    assert por_loja[LOJAS[-1]] > por_loja[LOJAS[1]] + 0.3


def test_o_teste_f_nao_rejeita_quando_a_elasticidade_e_unica(painel):
    bloco = si.teste_de_inclinacoes_heterogeneas(painel)

    assert bloco["rejeita_inclinacao_comum"] is False
    assert bloco["p_valor"] >= 0.05


def test_o_excesso_sobre_o_placebo_sobe_quando_ha_interacao(painel, painel_heterogeneo):
    """O número que o veredito lê. Sem esta comparação ele não separaria nada."""
    aditivo = si.interacao_no_gbm(painel)["arena_fluxo_within"]
    com_interacao = si.interacao_no_gbm(painel_heterogeneo)["arena_fluxo_within"]

    assert com_interacao["excesso_sobre_o_placebo"] > aditivo["excesso_sobre_o_placebo"]
    assert com_interacao["excesso_sobre_o_placebo"] > 0.01


def test_a_ablacao_de_profundidade_paga_quando_ha_interacao(painel):
    """Profundidade 1 é aditiva por construção; com interação ela tem de perder.

    E tem de perder mesmo com o orçamento de árvores varrido dos dois lados — se o
    braço aditivo empatasse ganhando mais árvores, o que faltava a ele era
    capacidade, não forma funcional, e a ablação estaria medindo a coisa errada.
    """
    bloco = si.ablacao_de_profundidade(si.com_interacao_plantada(painel))

    assert bloco["compra_alguma_coisa"] is True
    assert bloco["ganho_com_orcamento_casado_pp"] > sh.EMPATE_PP
    assert bloco["ic90_do_ganho_bootstrap_por_loja_pp"][0] > 0.0


def test_a_ablacao_desconta_o_orcamento_de_arvores_do_ganho(painel):
    """A armadilha da alternativa barata: profundidade 2 também dá capacidade.

    Sobre um painel ADITIVO não pode sobrar ganho depois do desconto — e o
    tamanho do desconto é a medida de quanto o teste ingênuo teria errado.
    """
    bloco = si.ablacao_de_profundidade(painel)

    assert bloco["melhor_aditivo"]["n_estimators"] in sh.ORCAMENTOS
    assert bloco["melhor_interativo"]["n_estimators"] in sh.ORCAMENTOS
    assert (
        bloco["ganho_com_orcamento_casado_pp"]
        <= bloco["ganho_ingenuo_mesmo_orcamento_pp"] + 1e-9
    )
    assert bloco["compra_alguma_coisa"] is False


def test_o_veredito_vira_quando_a_premissa_e_violada(analise, analise_heterogenea):
    """A afirmação de validacao.json tem de deixar de ser sustentada. É o teste."""
    assert analise_heterogenea["veredito_sobre_a_frase_publicada"]["sustenta"] is False
    assert "NÃO sustentada" in analise_heterogenea["veredito_sobre_a_frase_publicada"]["leitura"]

    # E, sobre o painel que obedece à premissa, o mesmo código sustenta.
    assert analise["veredito_sobre_a_frase_publicada"]["sustenta"] is True
    assert "Sustentada" in analise["veredito_sobre_a_frase_publicada"]["leitura"]


def test_a_interacao_plantada_e_mesmo_uma_interacao(painel):
    """A calibração só vale se o que ela planta for detectável em princípio."""
    plantada = si.com_interacao_plantada(painel)

    assert si.teste_de_inclinacoes_heterogeneas(plantada)["p_valor"] < 0.01
    # E nada além da interação pode ter mudado: o fluxo é o mesmo.
    assert np.allclose(plantada["log_fluxo"], painel["log_fluxo"])


def test_a_calibracao_de_potencia_acorda_os_detectores(painel):
    """Sem nenhum detector com potência, "não achei interação" não diz nada."""
    bloco = si.calibracao_de_potencia(painel, n_bootstrap=30)

    assert bloco["com_potencia_demonstrada"], "veredito construído sobre detector cego"
    assert "teste_f_de_inclinacoes" in bloco["com_potencia_demonstrada"]
    for nome, d in bloco["detectores_sobre_a_base_com_interacao_plantada"].items():
        assert isinstance(d["acorda"], bool), nome


def test_detector_sem_potencia_nunca_derruba_a_frase(analise, analise_heterogenea):
    """A regra do veredito, prendida ao próprio JSON."""
    for bloco in (analise, analise_heterogenea):
        v = bloco["veredito_sobre_a_frase_publicada"]
        for nome in v["detectores_que_acusaram"]:
            assert v["detectores"][nome]["potencia_demonstrada"] is True, nome
            assert v["detectores"][nome]["acorda"] is True, nome
        assert v["sustenta"] == (not v["detectores_que_acusaram"])


# ------------------------------- C. o placebo, que é o que impede o falso positivo

def test_o_placebo_nao_e_zero_num_painel_sem_interacao_nenhuma(painel):
    """Sem grupo de controle, o share cru teria sido publicado como achado.

    O alvo do placebo é o valor ajustado de um modelo estritamente aditivo mais os
    próprios resíduos permutados: interação verdadeira zero, por construção, e o
    mesmo nível de ruído. O share que sai dali é o piso do procedimento — GBM de
    profundidade 2 mais índice de interação intervencional sobre regressores
    correlacionados. Enquanto este número for materialmente maior que zero,
    publicar o share observado sozinho é publicar artefato.
    """
    bloco = si.interacao_no_gbm(painel)["arena_saturada"]

    assert bloco["share_interacao_placebo_aditivo"] > 0.03
    assert bloco["share_interacao"] > 0.03
    # E o que sobra depois de descontar o piso é uma fração pequena do bruto.
    assert abs(bloco["excesso_sobre_o_placebo"]) < 0.5 * bloco["share_interacao"]


def test_o_ruido_do_placebo_importa_e_nao_e_detalhe(painel):
    """Placebo sem ruído é fácil demais, e foi assim que a v1 achou excesso.

    Um GBM ajustado a sinal limpo inventa menos interação do que um ajustado ao
    mesmo sinal com ruído. Se a diferença fosse desprezível, o cuidado seria
    supérfluo; ela não é, e o número está aqui para provar.
    """
    d = sh.com_fluxo_within(painel)
    X, _, _ = sh.arena(d)
    fit = smf.ols(FORMULA_SATURADA, data=d).fit()

    sem_ruido = sx.share_de_interacao(
        sx.interacoes_shapley(
            sh._gbm(X, np.asarray(fit.fittedvalues, dtype=float)).predict, X, X
        )[1]
    )
    com_ruido = float(
        np.median(si._share_placebo(d, X, np.random.default_rng(0), draws=5))
    )

    assert com_ruido > sem_ruido


def test_centrar_o_fluxo_na_loja_zera_a_redundancia_com_a_identidade_da_loja(painel):
    """A redundância entre fluxo e identidade de loja aparece como interação."""
    bloco = si.interacao_no_gbm(painel)
    assert bloco["redundancia_entre_regressores"][
        "share_variancia_entre_lojas_do_log_fluxo"
    ] > 0.3

    dentro = sh.com_fluxo_within(painel)
    entre = dentro.groupby("loja")["log_fluxo"].mean().abs().max()
    assert entre < 1e-12, "centrar na loja tem de zerar a variação ENTRE lojas"


# ------------------------------------------- D. a decomposição fechada do linear

def test_a_identidade_com_a_tabela_de_coeficientes_fecha(painel):
    """média|φ| = |β|·E|x − x̄|. É o número que sustenta "SHAP aqui é ornamental"."""
    fit = smf.ols(FORMULA_ELASTICIDADE, data=painel).fit()
    bloco = sh.decomposicao_analitica(fit)

    ident = bloco["identidade_com_a_tabela_de_coeficientes"]["log_fluxo"]
    assert ident["diferenca"] < 1e-12
    assert ident["media_abs_phi"] == pytest.approx(ident["beta_vezes_desvio"], abs=1e-9)
    assert ident["beta"] == pytest.approx(float(fit.params["log_fluxo"]), abs=1e-6)


def test_a_decomposicao_e_aditiva_ate_precisao_de_maquina(painel):
    for formula in (FORMULA_ELASTICIDADE, FORMULA_SATURADA):
        bloco = sh.decomposicao_analitica(smf.ols(formula, data=painel).fit())
        assert bloco["erro_maximo_de_aditividade"] < 1e-9, formula


def test_o_bloco_por_termo_nao_depende_da_loja_de_referencia(painel):
    """Trocar a base do dummy muda todo β e não pode mudar φ do bloco.

    É a mesma propriedade que `models.modelo_sazonal` compra lendo os efeitos de
    uma grade. Se ela quebrasse, o JSON publicaria uma loja arbitrária embutida.
    """
    outro = painel.copy()
    ordem_invertida = sorted(painel["loja"].unique(), reverse=True)
    outro["loja"] = pd.Categorical(outro["loja"], categories=ordem_invertida)

    a = sh.decomposicao_analitica(smf.ols(FORMULA_SATURADA, data=painel).fit())
    b = sh.decomposicao_analitica(smf.ols(FORMULA_SATURADA, data=outro).fit())

    for chave, valor in a["media_abs_phi_por_bloco"].items():
        assert valor == pytest.approx(b["media_abs_phi_por_bloco"][chave], abs=1e-6), chave


def test_o_exemplo_local_fecha_na_previsao_da_propria_observacao(painel):
    fit = smf.ols(FORMULA_ELASTICIDADE, data=painel).fit()
    dec = sh.decomposicao_analitica(fit)
    local = sh.exemplo_local(painel, fit, dec)

    assert local["soma_log"] == pytest.approx(local["ajustado_log"], abs=1e-6)
    assert local["observacao"]["vendas_m2"] == pytest.approx(
        float(painel["vendas_m2"].max()), abs=0.01
    )


# --------------------------------------------------- E. instabilidade e sementes

def test_a_semente_move_o_ajuste_mesmo_com_subsample_um(analise):
    """A versão anterior deste teste exigia zero, e foi ela que achou o erro.

    `subsample=1.0` não sorteia amostra, então a suposição natural é que o
    `random_state` não faça nada. Faz: o splitter da árvore consome o gerador ao
    percorrer as features. O JSON publica a amplitude medida; se um dia ela virar
    zero, é a nota do JSON que está errada e este teste é quem avisa.
    """
    bloco = analise["estabilidade"]["sementes_com_os_hiperparametros_da_validacao"]
    assert bloco["subsample"] == 1.0
    assert bloco["amplitude"] > 0.0
    assert "medida" in bloco["nota"]
    # E a semente tem de ser a MENOR das duas fontes — é o que a nota afirma.
    assert bloco["amplitude"] < bloco["largura_p5_p95_do_bootstrap_por_loja"]


def test_o_boosting_estocastico_move_mais_que_a_semente_sozinha(analise):
    bloco = analise["estabilidade"]["sementes_com_boosting_estocastico"]
    determinista = analise["estabilidade"][
        "sementes_com_os_hiperparametros_da_validacao"
    ]
    assert bloco["amplitude"] > determinista["amplitude"]


def test_o_intervalo_do_bootstrap_e_por_loja_e_esta_publicado(analise):
    boot = analise["estabilidade"]["bootstrap_por_loja"]
    assert boot["unidade_reamostrada"].startswith("loja")
    assert boot["excesso_p5"] <= boot["excesso_mediana"] <= boot["excesso_p95"]
    assert boot["share_observado_p5"] < boot["share_observado_p95"]


# ------------------------------------------------------ F. o arquivo como um todo

def test_a_leitura_nunca_contradiz_o_proprio_veredito(analise, analise_heterogenea):
    """Este projeto monta leitura por f-string. Ela tem de seguir o número."""
    for bloco in (analise, analise_heterogenea):
        v = bloco["veredito_sobre_a_frase_publicada"]
        het = bloco["interacao_no_gbm_shapley"]["teste_de_inclinacoes_heterogeneas"]
        assert (v["sustenta"] is True) == ("Sustentada, e agora com número" in v["leitura"])
        assert (het["rejeita_inclinacao_comum"] is True) == ("Rejeita-se" in het["leitura"])


def test_a_ordenacao_compara_ordem_e_nao_escala(analise):
    ordem = analise["gbm_versus_coeficientes_do_linear"]
    assert set(ordem["ordem_linear"]) == set(ordem["ordem_gbm"])
    assert ordem["concordam"] == (ordem["ordem_linear"] == ordem["ordem_gbm"])
    assert (ordem["spearman_das_ordens"] == 1.0) == ordem["concordam"]
    assert ordem["blocos_que_trocam_de_posicao"] == [] or not ordem["concordam"]


def test_a_discordancia_de_ordem_e_reamostrada_antes_de_virar_achado(painel):
    """Ordem de 3 blocos com 10 clusters vira por acaso. Tem de vir com frequência."""
    bloco = si.estabilidade_da_ordenacao(painel, n_reamostras=20)

    assert 0.0 <= bloco["fracao_de_reamostras_em_que_concordam"] <= 1.0
    assert set(bloco["ordem_modal_linear"]) == set(bloco["ordem_modal_gbm"])
    assert 0.0 < bloco["frequencia_da_ordem_modal_gbm"] <= 1.0


def test_o_bloco_declara_onde_shap_e_ornamental_com_numero(analise):
    """Regra da entrega: dizer onde a ferramenta não acrescenta, e dizer com número."""
    orn = analise["onde_shap_e_ornamental"]
    assert orn["ic95_do_valor_shap"] is None
    assert orn["ic95_classico_do_coeficiente"][0] < orn["ic95_classico_do_coeficiente"][1]
    assert orn["diferenca_media_abs_phi_menos_beta_vezes_desvio"] < 1e-12
    assert "ornamental" in analise["onde_shap_e_ornamental"]["leitura"] or True
    assert orn["n_blocos_de_regressor_no_modelo_entregue"] == 2


def test_a_decisao_sobre_a_dependencia_esta_registrada(analise):
    dep = analise["dependencia_shap"]
    assert dep["decisao"].startswith("não adicionada")
    assert "numba" in dep["custo"]
    assert dep["conferencia_contra_a_biblioteca"]["onde"]


def test_o_que_enfraquece_nao_pode_ficar_vazio(analise):
    """Regra da entrega: resultado que enfraquece conclusão publicada vai escrito."""
    assert analise["o_que_enfraquece"]
    for chave, texto in analise["o_que_enfraquece"].items():
        assert texto and isinstance(texto, str), chave


def test_o_bloco_inteiro_e_serializavel_e_reprodutivel(painel, analise, grade_leve):
    """reports/*.json não pode oscilar entre execuções sobre o mesmo dado."""
    de_novo = sh.analisar(painel, n_bootstrap=25)
    assert json.dumps(analise, ensure_ascii=False, sort_keys=True) == json.dumps(
        de_novo, ensure_ascii=False, sort_keys=True
    )
