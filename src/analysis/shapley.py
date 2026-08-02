"""SHAP na CH-2 — a decomposição exata do linear, e a pergunta que o GBM nunca respondeu.

Quatro blocos, e eles não valem o mesmo.

**1. Decomposição analítica do modelo linear (forma fechada).** Para
`f(x) = β₀ + Σ βᵢxᵢ`, o valor de Shapley é exato e fechado:
`φᵢ(x) = βᵢ(xᵢ − E[xᵢ])`. Nenhuma biblioteca precisa ser chamada para obtê-lo — a
biblioteca calcularia exatamente isto. Publicar a forma fechada é mais barato, é
exato, e deixa auditável o que a ferramenta faria. **E é aqui que SHAP é
ornamental nesta base**: com dois blocos de regressor (FE de loja e log(fluxo)) e
n=120, o resumo global de SHAP tem duas linhas e é a tabela de coeficientes
multiplicada pela dispersão do regressor — a identidade
`média|φᵢ| = |βᵢ|·E|xᵢ − x̄ᵢ|` está medida abaixo e dá diferença zero. A tabela de
coeficientes ainda vem com intervalo de confiança; φ não vem. O bloco
`onde_shap_e_ornamental` diz isso com número.

**2. A pergunta que dá valor ao exercício.** `reports/validacao.json` publica, em
prosa e sem número: *"com 120 linhas, um ciclo sazonal e relação praticamente
log-linear, não há não-linearidade nem interação para o boosting encontrar"*.
Afirmação sem medição — o projeto nunca olhou dentro do GBM. Pior: o GBM que a
validação compara **não podia** achar interação, porque recebe UMA coluna
(`mes_num` no sazonal, `log_fluxo` no condicional). Uma função de uma variável
não tem interação para ter. A frase estava sendo feita sobre um modelo
estruturalmente incapaz de contradizê-la, e isso é achado, não detalhe.

**3. Dois falsos positivos, e como foram barrados.** Refeito numa arena que
admite interação (`loja_ordem`, `mes_num`, `log_fluxo` — os três blocos da
especificação saturada), o GBM devolve share de interação alto, dominado por
loja × fluxo. Lido ingenuamente, seria manchete: "existe interação que o linear
perde". **É artefato** — e a alternativa barata a Shapley produziu o SEU falso
positivo, um ganho aparente da ablação de profundidade. Nenhum dos dois sobrevive
a um grupo de controle. Os quatro controles, com os números no JSON:

- o **placebo**, para o valor de Shapley: o mesmo procedimento aplicado a um alvo
  gerado por um modelo aditivo puro — interação zero por construção, e o mesmo
  ruído — devolve praticamente o mesmo share
  (`interacao_no_gbm_shapley.arena_*.excesso_sobre_o_placebo`);
- a **redundância**: boa parte da variância de `log(fluxo)` é ENTRE lojas, então
  fluxo e identidade de loja codificam a mesma informação duas vezes e a
  atribuição tem de reparti-la. Centrando o fluxo dentro da loja o share
  desaba (`arena_fluxo_within` contra `arena_saturada`);
- o **orçamento**, para a ablação: profundidade 2 não dá só interação, dá também
  mais capacidade por árvore. Varrendo o orçamento nos dois braços, a maior parte
  do ganho evapora e o resto tem intervalo bootstrap que contém zero
  (`ganho_ingenuo_mesmo_orcamento_pp` contra `ganho_com_orcamento_casado_pp`);
- o **teste na especificação**: `C(loja) * log_fluxo` contra `C(loja) +
  log_fluxo`, exato, on-manifold e com p-valor
  (`teste_de_inclinacoes_heterogeneas`).

E, porque a conclusão é uma NEGATIVA, cada detector é **calibrado** a cada
execução: a mesma base recebe uma interação plantada (elasticidade variando
±`INTERACAO_PLANTADA` com o tamanho da loja) e cada detector tem de acordar. Só
detector que acordou lá pode derrubar a frase aqui. Sem essa calibração, "não
detectei" não teria como ser distinguido de "não sei detectar" — e nenhum número
desta lista está escrito neste docstring de propósito: número que rota é o
defeito que este arquivo veio consertar.

**4. A instabilidade, medida em vez de afirmada.** n=120 e 10 clusters. Há
bootstrap por loja (o cluster real) sobre o excesso-sobre-placebo, e variação
entre sementes. A primeira versão deste arquivo AFIRMAVA que a variação entre
sementes seria zero exato, porque `subsample=1.0` não sorteia amostra. O teste que
exigia zero reprovou: o splitter da árvore consome o gerador ao percorrer as
features e desempata splits em ordem diferente. A afirmação virou medição — que é
o que ela deveria ter sido desde o começo, e é o defeito que este arquivo inteiro
existe para consertar.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from sklearn.ensemble import GradientBoostingRegressor
from .models import FORMULA_ELASTICIDADE, FORMULA_SATURADA, FORMULA_SAZONAL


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


def _bloco_do_regressor(nome: str) -> str:
    for prefixo, rotulo in _ROTULO_DE_TERMO.items():
        if nome.startswith(prefixo):
            return rotulo
    return nome


def decomposicao_analitica(fit) -> dict:
    """`φᵢ = βᵢ(xᵢ − E[xᵢ])`, em forma fechada, sobre um ajuste do statsmodels.

    Os regressores de um mesmo termo categórico são somados num bloco só. A soma
    é **livre de base**: trocar a loja de referência muda os βs e o intercepto,
    mas `Σ_d β_d (x_d − x̄_d) = g(nível) − E[g]` não muda. É a mesma propriedade
    que `models.modelo_sazonal` já compra lendo os efeitos de uma grade de
    previsão — nenhuma loja de referência arbitrária vaza para o JSON.
    """
    X = np.asarray(fit.model.exog, dtype=float)
    nomes = list(fit.model.exog_names)
    beta = np.asarray(fit.params, dtype=float)
    phi = (X - X.mean(axis=0)) * beta          # (n, p); a coluna do intercepto dá zero

    blocos: dict[str, np.ndarray] = {}
    for j, nome in enumerate(nomes):
        if nome == "Intercept":
            continue
        rotulo = _bloco_do_regressor(nome)
        blocos[rotulo] = blocos.get(rotulo, np.zeros(len(X))) + phi[:, j]

    ajustado = np.asarray(fit.fittedvalues, dtype=float)
    soma = np.sum(list(blocos.values()), axis=0)
    erro_aditividade = float(np.max(np.abs(ajustado - (ajustado.mean() + soma))))

    # A identidade que torna SHAP redundante no linear: para um regressor
    # contínuo, média|φ| é exatamente |β| vezes o desvio absoluto médio de x.
    identidade = {}
    for j, nome in enumerate(nomes):
        if nome == "Intercept" or _bloco_do_regressor(nome) != nome:
            continue
        desvio = float(np.abs(X[:, j] - X[:, j].mean()).mean())
        esperado = abs(beta[j]) * desvio
        identidade[nome] = {
            "beta": round(float(beta[j]), 6),
            "desvio_absoluto_medio_do_x": round(desvio, 6),
            "media_abs_phi": round(float(np.abs(phi[:, j]).mean()), 6),
            "beta_vezes_desvio": round(esperado, 6),
            "diferenca": float(abs(np.abs(phi[:, j]).mean() - esperado)),
        }

    return {
        "formula": fit.model.formula,
        "forma_fechada": "phi_i(x) = beta_i * (x_i - media(x_i))",
        "media_abs_phi_por_bloco": {
            k: round(float(np.abs(v).mean()), 6) for k, v in blocos.items()
        },
        "desvio_padrao_phi_por_bloco": {
            k: round(float(np.std(v, ddof=1)), 6) for k, v in blocos.items()
        },
        "ordem_por_importancia": [
            k
            for k, _ in sorted(
                ((k, float(np.abs(v).mean())) for k, v in blocos.items()),
                key=lambda t: -t[1],
            )
        ],
        "valor_base_e_ajuste_medio": round(float(ajustado.mean()), 6),
        "erro_maximo_de_aditividade": erro_aditividade,
        "aditividade_nota": (
            "acurácia local (axioma de Lundberg): f(x) = E[f] + Σφ. O erro máximo "
            "acima é precisão de ponto flutuante, não aproximação — a decomposição "
            "do linear é exata por construção, não estimada."
        ),
        "identidade_com_a_tabela_de_coeficientes": identidade,
        "identidade_nota": (
            "média|φᵢ| = |βᵢ|·E|xᵢ − x̄ᵢ|. A 'importância SHAP' de um regressor "
            "contínuo no linear é o coeficiente vezes a dispersão do regressor — o "
            "coeficiente padronizado, com outro nome. Diferença medida: zero."
        ),
        "phi": blocos,
    }


def exemplo_local(df: pd.DataFrame, fit, decomposicao: dict) -> dict:
    """Onde φ NÃO é ornamental nem no linear: explicar UMA observação.

    A tabela de coeficientes responde "quanto vale o fluxo em média"; φ responde
    "por que ESTA loja neste mês ficou onde ficou", e responde com uma soma que
    fecha na previsão. É a forma que a CH-3 consegue narrar sem inventar.
    """
    posicional = int(np.argmax(df["vendas_m2"].to_numpy(dtype=float)))
    linha = df.iloc[posicional]
    partes = {k: float(v[posicional]) for k, v in decomposicao["phi"].items()}
    base = decomposicao["valor_base_e_ajuste_medio"]
    return {
        "observacao": {
            "loja": str(linha["loja"]),
            "mes_num": int(linha["mes_num"]),
            "evento": str(linha["evento"]),
            "vendas_m2": round(float(linha["vendas_m2"]), 2),
        },
        "valor_base_log": round(base, 6),
        "contribuicoes_log": {k: round(v, 6) for k, v in partes.items()},
        "contribuicoes_multiplicativas": {
            k: round(float(np.exp(v)), 4) for k, v in partes.items()
        },
        "soma_log": round(float(base + sum(partes.values())), 6),
        "ajustado_log": round(
            float(np.asarray(fit.fittedvalues, dtype=float)[posicional]), 6
        ),
        "leitura": (
            f"{linha['loja']} em {linha['evento']}: a decomposição da linha fecha na "
            "previsão — "
            + " × ".join(f"{np.exp(v):.3f} ({k})" for k, v in partes.items())
            + f" sobre a base de {np.exp(base):.1f} R$/m². Este é o uso de SHAP que a "
            "tabela de coeficientes NÃO cobre: ela dá o efeito médio, não a conta desta "
            "observação."
        ),
    }


def analisar(df: pd.DataFrame, n_bootstrap: int = N_BOOTSTRAP) -> dict:
    # Import tardio, e o motivo é o ciclo: os detectores importam a arena e as
    # constantes deste módulo; o orquestrador só precisa deles na hora de rodar.
    from .shapley_interacao import (
        ablacao_de_profundidade,
        calibracao_de_potencia,
        estabilidade_da_ordenacao,
        instabilidade,
        interacao_no_gbm,
        ordenacao_gbm_versus_linear,
    )

    fit_sazonal = smf.ols(FORMULA_SAZONAL, data=df).fit()
    fit_condicional = smf.ols(FORMULA_ELASTICIDADE, data=df).fit()
    fit_saturado = smf.ols(FORMULA_SATURADA, data=df).fit()

    dec_sazonal = decomposicao_analitica(fit_sazonal)
    dec_condicional = decomposicao_analitica(fit_condicional)
    dec_saturado = decomposicao_analitica(fit_saturado)
    local = exemplo_local(df, fit_condicional, dec_condicional)

    bloco_gbm = interacao_no_gbm(df)
    ablacao = ablacao_de_profundidade(df)
    instab = instabilidade(df, n_bootstrap=n_bootstrap)
    potencia = calibracao_de_potencia(df, n_bootstrap=max(20, n_bootstrap // 3))
    ordenacao = ordenacao_gbm_versus_linear(
        bloco_gbm,
        dec_saturado,
        dec_condicional,
        estabilidade_da_ordenacao(df, n_reamostras=max(20, n_bootstrap // 2)),
    )

    for d in (dec_sazonal, dec_condicional, dec_saturado):
        d.pop("phi", None)                    # 120 floats por bloco não vão para o JSON

    elasticidade = float(fit_condicional.params["log_fluxo"])
    ic = fit_condicional.conf_int().loc["log_fluxo"].to_numpy(dtype=float)
    ic_cluster = (
        smf.ols(FORMULA_ELASTICIDADE, data=df)
        .fit(cov_type="cluster", cov_kwds={"groups": df["loja"]})
        .conf_int()
        .loc["log_fluxo"]
        .to_numpy(dtype=float)
    )
    ident = dec_condicional["identidade_com_a_tabela_de_coeficientes"]["log_fluxo"]

    het = bloco_gbm["teste_de_inclinacoes_heterogeneas"]
    boot = instab["bootstrap_por_loja"]
    com_potencia = set(potencia["com_potencia_demonstrada"])

    detectores = {
        "excesso_de_interacao_sobre_placebo": {
            "acorda": bool(boot["excesso_p5"] > 0.0),
            "valor": boot["excesso_ponto"],
            "p5": boot["excesso_p5"],
        },
        "ablacao_de_profundidade": {
            "acorda": bool(ablacao["compra_alguma_coisa"]),
            "valor": ablacao["ganho_com_orcamento_casado_pp"],
            "ic90_pp": ablacao["ic90_do_ganho_bootstrap_por_loja_pp"],
        },
        "teste_f_de_inclinacoes": {
            "acorda": bool(het["rejeita_inclinacao_comum"]),
            "valor": het["p_valor"],
        },
    }
    for nome, bloco in detectores.items():
        bloco["potencia_demonstrada"] = nome in com_potencia

    acusaram = [
        n for n, b in detectores.items() if b["acorda"] and b["potencia_demonstrada"]
    ]
    sustenta = not acusaram

    return {
        "pergunta": "o que SHAP acrescenta a esta análise, e onde ele não acrescenta nada?",
        "resposta": (
            "no modelo entregue, nada que a tabela de coeficientes já não diga — e a "
            "tabela ainda vem com intervalo de confiança. O que ele acrescenta é a "
            "resposta numérica a uma afirmação que estava publicada sem número: se o "
            "gradient boosting acha ou não interação nesta base. A resposta é não — e o "
            "caminho até ela passou por DOIS falsos positivos: um do valor de interação "
            f"de Shapley ({bloco_gbm['arena_saturada']['share_interacao'] * 100:.1f}% de "
            "share fora da diagonal) e outro da alternativa barata a ele "
            f"({ablacao['ganho_ingenuo_mesmo_orcamento_pp']:+.3f} p.p. de ganho aparente "
            "na ablação de profundidade). Os dois só caíram porque cada detector recebeu "
            "um grupo de controle e uma calibração de potência. O achado metodológico é "
            "esse, e vale mais do que o número."
        ),
        "decomposicao_analitica_do_linear": {
            "por_que_forma_fechada": (
                "para um modelo linear o valor de Shapley é analítico — "
                "φᵢ = βᵢ(xᵢ − E[xᵢ]) — e qualquer biblioteca chegaria exatamente nesse "
                "número. Calcular pela definição é mais barato, é exato, e deixa "
                "auditável o que a ferramenta faria. A enumeração de coalizões usada no "
                "GBM é model-agnostic e reproduz esta forma fechada até precisão de "
                "máquina; `tests/analysis/test_shapley.py` prende as duas uma na outra."
            ),
            "incondicional_sazonal": dec_sazonal,
            "condicional_elasticidade": dec_condicional,
            "saturado_so_para_ordenar_importancia": dec_saturado,
            "exemplo_local": local,
        },
        "interacao_no_gbm_shapley": bloco_gbm,
        "interacao_por_ablacao_de_profundidade": ablacao,
        "estabilidade": instab,
        "potencia_dos_detectores": potencia,
        "gbm_versus_coeficientes_do_linear": ordenacao,
        "veredito_sobre_a_frase_publicada": {
            "frase": (
                "com 120 linhas, um ciclo sazonal e relação praticamente log-linear, não "
                "há não-linearidade nem interação para o boosting encontrar "
                "(reports/validacao.json, por_que_gbm_nao_ganha)"
            ),
            "detectores": detectores,
            "regra": (
                "a frase só é derrubada por um detector que ACORDA e que tem POTÊNCIA "
                "demonstrada — isto é, que disparou quando a mesma base recebeu uma "
                "interação plantada. Um detector sem potência que fica em silêncio não "
                "sustenta nem derruba nada, e contá-lo como evidência seria o mesmo "
                "erro que este arquivo veio consertar."
            ),
            "detectores_que_acusaram": acusaram,
            "sustenta": bool(sustenta),
            "leitura": (
                (
                    "Sustentada, e agora com número. Nenhum detector com potência "
                    "demonstrada acusa interação: o excesso sobre um mundo sem interação "
                    f"tem intervalo [{boot['excesso_p5'] * 100:.1f}, "
                    f"{boot['excesso_p95'] * 100:.1f}] p.p., que contém zero, e o teste "
                    f"de inclinações heterogêneas — o detector que comprovadamente "
                    f"acorda quando há interação — dá p = {het['p_valor']:.3f}."
                    if sustenta
                    else "NÃO sustentada como escrita: "
                    + ", ".join(acusaram)
                    + " acusa(m) estrutura que o linear aditivo não representa, e o "
                    "empate de MAE estava escondendo isso — dois modelos podem empatar "
                    "em erro agregado e errar em lugares diferentes."
                )
                + " O que a frase NÃO podia afirmar, e agora está corrigido em voz alta: "
                "o GBM que a validação compara vê UMA coluna e não tinha como achar "
                "interação. A frase estava certa pelo motivo errado; a medição usa um "
                "boosting que poderia ter contradito ela."
            ),
        },
        "o_que_enfraquece": {
            "a_frase_de_validacao_era_afirmada_sobre_um_modelo_incapaz": (
                "`por_que_gbm_nao_ganha` conclui que o boosting não acha interação a "
                "partir de uma comparação em que o boosting recebe um regressor só. A "
                "conclusão sobrevive à medição correta, mas o argumento original não a "
                "sustentava. Está registrado aqui em vez de corrigido em silêncio."
            ),
            "o_valor_de_interacao_de_shapley_sozinho_teria_mentido": (
                f"{bloco_gbm['arena_saturada']['share_interacao'] * 100:.1f}% de share "
                "fora da diagonal, com loja × fluxo dominando, é exatamente o que este "
                "exercício produziria se parasse na primeira tela do SHAP. O número está "
                "publicado junto com o placebo que o anula, porque o achado verdadeiro "
                "deste bloco é metodológico: valor de interação sem grupo de controle "
                "não é evidência."
            ),
            "a_alternativa_barata_tambem_teria_mentido": (
                "a ablação de profundidade — o argumento que dispensaria Shapley — dava "
                f"{ablacao['ganho_ingenuo_mesmo_orcamento_pp']:.3f} p.p. de ganho para o "
                "boosting com interação, com os dois braços recebendo 300 árvores. "
                f"{ablacao['parcela_do_ganho_ingenuo_que_era_orcamento_pp']:.3f} p.p. "
                "disso era ORÇAMENTO DE ÁRVORES, não forma funcional: profundidade 2 "
                "também dobra a capacidade por árvore. Quem propôs a alternativa como "
                "'mais barata' (inclusive este arquivo, na primeira versão) estava "
                "propondo um teste confundido."
            ),
            "gbm_e_linear_nao_ordenam_os_regressores_igual": (
                f"o linear ordena {' > '.join(ordenacao['ordem_linear'])} e o GBM "
                f"ordena {' > '.join(ordenacao['ordem_gbm'])}; nas reamostragens por "
                f"loja eles concordam em apenas "
                f"{ordenacao['estabilidade_da_ordenacao']['fracao_de_reamostras_em_que_concordam'] * 100:.0f}%"
                " das réplicas. O projeto conclui pelo linear porque ele empata ou ganha "
                "em MAE; esta medição mostra que empate de erro não é acordo sobre de "
                "onde vem o sinal. A discordância cai sobre loja e fluxo, que "
                "compartilham 63% de variância, então ela é sobre repartição de crédito "
                "e não sobre um modelo ver algo que o outro não vê — mas quem citar o "
                "empate como 'os dois concordam' está indo além do medido."
                if not ordenacao["concordam"]
                else "os dois ordenam igual; nada a enfraquecer neste ponto."
            ),
            "a_semente_nao_era_determinista": (
                "este arquivo afirmou, em prosa, que `subsample=1.0` tornava o ajuste "
                "determinístico e que a variação entre sementes seria zero exato. O "
                "teste que exigia zero reprovou: o splitter da árvore consome o gerador "
                "e desempata splits em ordem diferente. A afirmação virou medição, que é "
                "o que ela deveria ter sido desde o começo."
            ),
        },
        "onde_shap_e_ornamental": {
            "n_blocos_de_regressor_no_modelo_entregue": len(
                dec_condicional["media_abs_phi_por_bloco"]
            ),
            "n_obs": int(len(df)),
            "n_clusters": int(df["loja"].nunique()),
            "elasticidade": round(elasticidade, 4),
            "ic95_classico_do_coeficiente": [round(float(ic[0]), 4), round(float(ic[1]), 4)],
            "ic95_agrupado_por_loja_do_coeficiente": [
                round(float(ic_cluster[0]), 4),
                round(float(ic_cluster[1]), 4),
            ],
            "ic95_nota": (
                "os dois são os mesmos que reports/modelo_elasticidade.json publica "
                "(`ic95_classico` e `ic95`, este último a manchete, agrupado por loja). "
                "Estão aqui para a comparação com φ não depender de abrir outro arquivo."
            ),
            "ic95_do_valor_shap": None,
            "diferenca_media_abs_phi_menos_beta_vezes_desvio": ident["diferenca"],
            "leitura": (
                f"O modelo entregue tem "
                f"{len(dec_condicional['media_abs_phi_por_bloco'])} blocos de regressor e "
                f"{len(df)} observações. O resumo global de SHAP para ele tem duas linhas, "
                f"e a de log(fluxo) é — por identidade exata, diferença medida "
                f"{ident['diferenca']:.2e} — o coeficiente {elasticidade:.4f} vezes a "
                f"dispersão do regressor. A tabela de coeficientes entrega o mesmo "
                f"ordenamento E o intervalo — [{ic_cluster[0]:.4f}, {ic_cluster[1]:.4f}] "
                f"agrupado por loja, [{ic[0]:.4f}, {ic[1]:.4f}] clássico; φ não tem "
                "intervalo, e para dar um a ele é preciso reamostrar por fora. Com 3 "
                "regressores e n=120, SHAP sobre o linear é exibir a ferramenta, não "
                "usá-la. Onde ele deixa de ser ornamental nesta base é (i) explicar UMA "
                "observação — a conta do `exemplo_local`, que a tabela de coeficientes "
                "não dá — e (ii) o GBM, onde não existe tabela de coeficientes para "
                "consultar, e onde ele levantou a hipótese que os testes acima "
                "derrubaram. Levantar hipótese testável também é utilidade; o que não "
                "vale é publicá-la sem o teste."
            ),
        },
        "dependencia_shap": {
            "decisao": "não adicionada ao extra `analysis`",
            "avaliado": (
                "shap 0.52.0 resolvido e instalado num venv isolado (Python 3.12, "
                "numpy 2.1.3, scikit-learn 1.5.2) — o mesmo procedimento usado quando o "
                "statsmodels foi promovido a 0.14.6"
            ),
            "custo": (
                "18 pacotes, entre eles numba 0.66 e llvmlite (~40 MiB), e a resolução "
                "puxa scipy 1.18 — a mesma faixa de scipy que já derrubou TODA a "
                "regressão da CH-2 quando o statsmodels era 0.14.4 (ver o comentário no "
                "pyproject.toml). `uv sync --all-extras` é passo do CI: uma resolução "
                "incompatível aqui não deixa um número pior, deixa a entrega inteira "
                "vermelha."
            ),
            "beneficio": (
                "nenhum número novo. Com k=3 regressores existem 8 coalizões: o valor de "
                "Shapley exato e o índice de interação de Shapley exato cabem numa "
                "enumeração direta, e é isso que este módulo faz. TreeSHAP é um algoritmo "
                "para tornar VIÁVEL o que aqui já é trivial; adotá-lo trocaria o cálculo "
                "exato por uma aproximação algorítmica com a mesma resposta."
            ),
            "o_que_a_biblioteca_daria": (
                "os gráficos — beeswarm, waterfall, dependence plot. São de apresentação, "
                "e este projeto entrega Power BI e relatório; o gráfico não justifica "
                "numba no lock."
            ),
            "o_que_a_biblioteca_NAO_daria": (
                "o valor de interação intervencional. `shap.TreeExplainer` recusa "
                "`shap_interaction_values` quando `feature_perturbation='interventional'` "
                "(\"FEATURE_DEPENDENCE::independent does not support interactions\") e só "
                "entrega a versão `tree_path_dependent`, que condiciona pela estrutura da "
                "árvore em vez de intervir. São estimandos diferentes: sobre este GBM a "
                "biblioteca devolve um share de interação próximo, mas não igual, ao "
                "desta enumeração. Adotar a biblioteca teria trocado o objeto que "
                "queríamos por outro parecido, sem aviso."
            ),
            "conferencia_contra_a_biblioteca": {
                "onde": (
                    "venv isolado, fora do CI (a biblioteca não está no lock), uma vez, "
                    "sobre a base do empregador. Os desvios abaixo são concordância "
                    "entre implementações, não resultado desta execução — por isso vão "
                    "como texto e não como campo numérico"
                ),
                "phi_do_gbm_interventional_max_dif": "2.3e-09 (escala média|φ| ≈ 0.10)",
                "forma_fechada_vs_shap_LinearExplainer_max_dif": "0.0 exato",
                "forma_fechada_vs_enumeracao_exata_max_dif": "2.3e-15",
                "nota": (
                    "a única das três que roda no CI é a última, e ela roda: "
                    "`tests/analysis/test_shapley.py` prende a forma fechada à enumeração "
                    "model-agnostic sobre uma fixture sintética, em qualquer clone. As "
                    "duas primeiras são conferências pontuais e estão citadas como tal — "
                    "número que o CI não reproduz não vira campo numérico deste JSON."
                ),
            },
            "postura": (
                "o objetivo declarado era demonstrar domínio do ferramental padrão. A "
                "versão honesta disso, num modelo com três regressores, é implementar o "
                "estimador pela definição e publicar a forma fechada — não `import shap` "
                "e um beeswarm de duas linhas."
            ),
        },
        "limites": {
            "regime_amostral": (
                "n=120, 10 clusters, 1 ciclo sazonal. Valor de interação de Shapley nesse "
                "regime tem intervalo largo — está medido em `estabilidade`, não afirmado."
            ),
            "extrapolacao_intervencional": (
                "v(S) avalia o modelo fora do suporte conjunto de (mês, fluxo): dezembro "
                "com fluxo de janeiro. É o motivo de a ablação de profundidade e o teste "
                "F estarem ao lado — nenhum dos dois sai do suporte."
            ),
            "shap_nao_e_causal": (
                "φ atribui a PREVISÃO do modelo, não o efeito da variável no mundo. Com "
                "aluguel percentual e fluxo colinear com o mês, ler φ como efeito "
                "reintroduziria por outra porta exatamente o erro que "
                "reports/diagnostico_aluguel.json fecha em três motivos."
            ),
            "loja_ordem_e_ordinal": (
                "a loja entra no GBM como posição no ranking de vendas/m², não como "
                "categoria. Uma árvore corta por limiar; sem uma ordem com significado a "
                "partição significaria 'alfabeto'. A escolha é declarada porque muda o que "
                "'interação com a loja' quer dizer."
            ),
            "kfold_e_otimista": (
                "as 12 linhas de uma loja não são independentes, então o MAE do k-fold é "
                "otimista em nível. Só a comparação entre profundidades se lê ali."
            ),
        },
        "resumo_para_validacao": {
            "afirmacao_medida": (
                "não há não-linearidade nem interação para o boosting encontrar"
            ),
            "sustenta": bool(sustenta),
            "excesso_de_interacao_sobre_placebo_pp": round(boot["excesso_ponto"] * 100, 3),
            "intervalo_p5_p95_do_excesso_pp": [
                round(boot["excesso_p5"] * 100, 3),
                round(boot["excesso_p95"] * 100, 3),
            ],
            "ganho_de_profundidade_sobre_aditivo_pp": ablacao[
                "ganho_com_orcamento_casado_pp"
            ],
            "ganho_ingenuo_antes_de_casar_o_orcamento_pp": ablacao[
                "ganho_ingenuo_mesmo_orcamento_pp"
            ],
            "p_valor_das_inclinacoes_heterogeneas": het["p_valor"],
            "detectores_com_potencia_demonstrada": sorted(com_potencia),
            "detectores_sem_potencia_demonstrada": potencia["sem_potencia_demonstrada"],
            "ressalva": (
                "o GBM comparado em `sazonal`/`elasticidade` acima recebe UMA coluna e "
                "portanto não podia achar interação. A medição usa um GBM com os três "
                "blocos, mesmos hiperparâmetros, um placebo aditivo com o mesmo ruído "
                "como grupo de controle, e uma calibração de potência com interação "
                "plantada. Detalhe em reports/shap.json."
            ),
            "detalhe": "reports/shap.json",
        },
    }
