"""A interação medida com controles: placebo, redundância, orçamento, potência.

Seções 2-6 do argumento (ver o docstring de `shapley.py`): interação no GBM com
placebo e controle linear, ablação de profundidade com orçamento casado,
instabilidade por bootstrap e sementes, calibração com interação plantada, e a
ordenação GBM x linear. Extraído de `shapley.py` (CH-2) sem mudança de
comportamento.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from sklearn.linear_model import LinearRegression
from .models import FORMULA_ELASTICIDADE, FORMULA_SATURADA
# O MAE percentual e a centragem within vêm da validação de propósito: dois
# módulos definindo a mesma métrica é como um projeto acaba com dois números
# para uma quantidade só.
from .validation import _centrar_por_loja, _erro_pct
from .shapley_base import EMPATE_PP, FEATURES, GBM_KWARGS, INTERACAO_PLANTADA, N_BOOTSTRAP, N_FOLDS, N_PLACEBO, N_SEMENTES, ORCAMENTOS, PROFUNDIDADES, PROFUNDIDADES_KFOLD, SEED, _gbm, arena, com_fluxo_within
from .shapley_exact import _pares_de_interacao, interacoes_shapley, share_de_interacao, valores_shapley
from .shapley_analitico import decomposicao_analitica



# ----------------------------------- 2. a interação, medida com placebo e controle

def _alvo_placebo(d: pd.DataFrame, rng: np.random.Generator) -> np.ndarray:
    """Um alvo com interação verdadeira ZERO e o mesmo ruído do alvo real.

    Valor ajustado da especificação saturada — estritamente aditiva nos três
    blocos — mais os próprios resíduos permutados. As duas metades importam. Sem
    a parte aditiva o placebo não teria a estrutura do problema; **sem o ruído ele
    fica fácil demais**, e foi assim que a primeira versão deste arquivo mediu um
    piso baixo e concluiu que havia excesso de interação sobre a base real. Um GBM
    ajustado a sinal limpo inventa menos interação do que um ajustado a sinal com
    ruído, e a diferença é da ordem do efeito que se está tentando medir.
    """
    fit = smf.ols(FORMULA_SATURADA, data=d).fit()
    return np.asarray(fit.fittedvalues, dtype=float) + rng.permutation(
        np.asarray(fit.resid, dtype=float)
    )


def _share_placebo(
    d: pd.DataFrame, X: np.ndarray, rng: np.random.Generator, draws: int = 1, **kwargs
) -> list[float]:
    saida = []
    for _ in range(draws):
        _, Phi = interacoes_shapley(
            _gbm(X, _alvo_placebo(d, rng), **kwargs).predict, X, X
        )
        saida.append(share_de_interacao(Phi))
    return saida


def _bloco_de_arena(d: pd.DataFrame, rotulo: str, nota: str) -> dict:
    """Share de interação observado, e o mesmo número sobre um alvo SEM interação.

    O placebo é a peça que impede o falso positivo: é o quanto um GBM de
    profundidade 2 mais um índice de interação intervencional produzem sozinhos,
    sobre este desenho e este nível de ruído, sem nada para achar.
    """
    X, y, _ = arena(d)

    gbm = _gbm(X, y)
    phi, Phi = interacoes_shapley(gbm.predict, X, X)
    share = share_de_interacao(Phi)

    placebos = _share_placebo(d, X, np.random.default_rng(SEED), draws=N_PLACEBO)
    share_placebo = float(np.median(placebos))

    m = np.abs(Phi).mean(axis=0)
    return {
        "rotulo": rotulo,
        "nota": nota,
        "media_abs_phi": {
            FEATURES[i]: round(float(np.abs(phi[:, i]).mean()), 6)
            for i in range(len(FEATURES))
        },
        "efeitos_principais_diagonal": {
            FEATURES[i]: round(float(m[i, i]), 6) for i in range(len(FEATURES))
        },
        "share_interacao": round(share, 6),
        "share_interacao_placebo_aditivo": round(share_placebo, 6),
        "share_placebo_faixa": [
            round(float(np.min(placebos)), 6),
            round(float(np.max(placebos)), 6),
        ],
        "n_sorteios_do_placebo": N_PLACEBO,
        "excesso_sobre_o_placebo": round(share - share_placebo, 6),
        "interacoes_por_par": _pares_de_interacao(Phi),
        "r2_in_sample": round(float(gbm.score(X, y)), 6),
    }


def _redundancia_entre_loja_e_fluxo(df: pd.DataFrame) -> dict:
    g = df.groupby("loja")["log_fluxo"]
    media_geral = float(df["log_fluxo"].mean())
    ss_entre = float((g.size() * (g.mean() - media_geral) ** 2).sum())
    ss_total = float(((df["log_fluxo"] - media_geral) ** 2).sum())
    X, _, _ = arena(df)
    return {
        "share_variancia_entre_lojas_do_log_fluxo": round(ss_entre / ss_total, 6),
        "share_nota": "SS_entre / SS_total, mesma decomposição de rent_diagnostics",
        "corr_loja_ordem_com_log_fluxo": round(float(np.corrcoef(X[:, 0], X[:, 2])[0, 1]), 6),
        "corr_mes_com_log_fluxo": round(float(np.corrcoef(X[:, 1], X[:, 2])[0, 1]), 6),
        "leitura": (
            f"{ss_entre / ss_total * 100:.0f}% da variância de log(fluxo) é ENTRE lojas. "
            "No nível, fluxo e identidade de loja carregam a mesma informação, e uma "
            "atribuição tem de repartir o que é comum aos dois — o que sai como "
            "'interação' sem que exista interação. É por isso que a segunda arena "
            "centra o fluxo dentro da loja."
        ),
    }


def teste_de_inclinacoes_heterogeneas(df: pd.DataFrame) -> dict:
    """A hipótese que o SHAP parecia levantar, testada na especificação.

    Se a elasticidade fosse diferente por loja, `C(loja) * log_fluxo` ajustaria
    significativamente melhor que `C(loja) + log_fluxo`. Este teste é exato, é
    on-manifold (não avalia nada fora do suporte) e vem com p-valor — três coisas
    que o valor de interação de Shapley não tem. É a razão de o achado aparente
    do bloco anterior não virar manchete.
    """
    restrito = smf.ols(FORMULA_ELASTICIDADE, data=df).fit()
    livre = smf.ols("log_vendas ~ C(loja) * log_fluxo", data=df).fit()
    f, p, gl = livre.compare_f_test(restrito)
    por_loja = {}
    base = float(livre.params["log_fluxo"])
    for nome, valor in livre.params.items():
        if nome.startswith("C(loja)[T.") and ":log_fluxo" in nome:
            loja = nome.split("[T.")[1].split("]")[0]
            por_loja[loja] = round(base + float(valor), 4)
    return {
        "restrito": FORMULA_ELASTICIDADE,
        "livre": "log_vendas ~ C(loja) * log_fluxo",
        "f": round(float(f), 4),
        "p_valor": round(float(p), 6),
        "graus_de_liberdade_do_numerador": int(gl),
        "r2_restrito": round(float(restrito.rsquared), 6),
        "r2_livre": round(float(livre.rsquared), 6),
        "elasticidade_por_loja_no_modelo_livre": por_loja,
        "rejeita_inclinacao_comum": bool(p < 0.05),
        "leitura": (
            f"F({int(gl)}, {int(livre.df_resid)}) = {f:.2f}, p = {p:.3f}. "
            + (
                "Não se rejeita a inclinação comum: não há evidência de que a "
                "elasticidade mude de loja para loja. A 'interação loja × fluxo' que os "
                "valores de Shapley destacam não sobrevive a um teste que não sai do "
                "suporte dos dados — e a premissa de elasticidade única do modelo "
                "condicional entregue fica com uma medição atrás dela, que antes não "
                "tinha."
                if p >= 0.05
                else "Rejeita-se a inclinação comum: a elasticidade MUDA por loja, e o "
                "modelo condicional entregue, que estima uma só, está agregando coisas "
                "diferentes. Isso é achado e enfraquece a manchete."
            )
        ),
    }


def interacao_no_gbm(df: pd.DataFrame) -> dict:
    """A resposta numérica para "não há interação para o boosting encontrar"."""
    saturada = _bloco_de_arena(
        df,
        "arena_saturada",
        "log(fluxo) em nível — o análogo exato de log_vendas ~ C(loja) + C(mes_num) "
        "+ log_fluxo, e por isso a arena comparável com o linear",
    )
    within = _bloco_de_arena(
        com_fluxo_within(df),
        "arena_fluxo_within",
        "log(fluxo) centrado na própria loja — remove a redundância entre fluxo e "
        "identidade de loja, e é a arena onde 'interação' significa estrutura e não "
        "informação contada duas vezes",
    )

    # Controle do estimador: um modelo LINEAR não tem interação alguma, então o
    # procedimento tem de devolver zero exato sobre ele. Se não devolvesse, o
    # defeito estaria na implementação, não nos dados.
    X, y, _ = arena(df)
    _, Phi_lin = interacoes_shapley(LinearRegression().fit(X, y).predict, X, X)
    controle = share_de_interacao(Phi_lin)

    redundancia = _redundancia_entre_loja_e_fluxo(df)
    het = teste_de_inclinacoes_heterogeneas(df)

    return {
        "por_que_esta_arena": (
            "o GBM que `reports/validacao.json` compara recebe UMA coluna (`mes_num` "
            "no sazonal, `log_fluxo` no condicional). Uma função de uma variável não "
            "tem interação para ter — aquele GBM não podia achar interação nem se ela "
            "existisse, e a frase 'não há interação para o boosting encontrar' estava "
            "sendo afirmada sobre um modelo incapaz de contradizê-la. Para a frase "
            "poder ser testada, o boosting precisa dos três blocos ao mesmo tempo. "
            "Mesmos hiperparâmetros, arena diferente."
        ),
        "alvo": "log_vendas",
        "features": list(FEATURES),
        "hiperparametros": dict(GBM_KWARGS),
        "arena_saturada": saturada,
        "arena_fluxo_within": within,
        "controle_do_estimador_modelo_linear": {
            "share_interacao": round(controle, 12),
            "nota": (
                "o mesmo estimador sobre um modelo linear, que não tem interação por "
                "construção. Zero exato — o procedimento não fabrica interação sozinho; "
                "o que ele fabrica, ele fabrica junto com a árvore, e é isso que o "
                "placebo mede."
            ),
        },
        "redundancia_entre_regressores": redundancia,
        "teste_de_inclinacoes_heterogeneas": het,
        "leitura": (
            f"Na arena saturada, {saturada['share_interacao'] * 100:.1f}% da atribuição "
            f"média vive fora da diagonal, e o par dominante é loja × fluxo "
            f"({saturada['interacoes_por_par']['loja_ordem_x_log_fluxo'] * 100:.1f}%). "
            "Lido sozinho, isso seria manchete. Não é: o MESMO procedimento aplicado a "
            "um alvo gerado por um modelo aditivo puro — interação zero por construção "
            f"— devolve {saturada['share_interacao_placebo_aditivo'] * 100:.1f}%, de "
            f"modo que o excesso do dado real sobre o placebo é de "
            f"{saturada['excesso_sobre_o_placebo'] * 100:.1f} p.p. "
            f"Centrando o fluxo dentro da loja, que é onde os dois regressores param de "
            f"contar a mesma coisa, o share cai para {within['share_interacao'] * 100:.1f}% "
            f"contra placebo de {within['share_interacao_placebo_aditivo'] * 100:.1f}%. "
            f"E o teste de inclinações heterogêneas, que é exato e não extrapola, dá "
            f"p = {het['p_valor']:.3f}. Três medições, mesma conclusão: o que o valor de "
            "interação mostra aqui é o procedimento, não os dados."
        ),
    }


# ------------------------------------------- 3. a interação sem Shapley: ablação

def _loso_por_profundidade(df: pd.DataFrame, profundidade: int) -> dict:
    """LOSO idêntico ao de `validation.loso`, com mês e fluxo no mesmo modelo.

    `loja_ordem` fica de fora aqui de propósito: a loja retida não tem posição
    estimada, e inventar uma seria exatamente o vazamento que o LOSO existe para
    não ter. Esta ablação portanto cobre `mes × fluxo`; quem cobre `loja × fluxo`
    é o k-fold abaixo e o teste de inclinações heterogêneas acima.
    """
    reais, previstos = [], []
    for fora in sorted(df["loja"].unique()):
        treino = df[df["loja"] != fora]
        teste = df[df["loja"] == fora]

        y_tr = (
            treino["log_vendas"]
            - treino.groupby("loja")["log_vendas"].transform("mean")
        ).to_numpy(dtype=float)
        X_tr = treino[["mes_num", "log_fluxo"]].to_numpy(dtype=float)
        X_te = teste[["mes_num", "log_fluxo"]].to_numpy(dtype=float)
        # `mes_num` é a mesma identidade em toda loja e nunca é centrado;
        # `log_fluxo` é desvio within e tem de ser. Mesma regra de
        # `validation._precisa_centrar`, aplicada coluna a coluna.
        X_tr[:, 1:] = _centrar_por_loja(X_tr[:, 1:], treino["loja"])
        X_te[:, 1:] = X_te[:, 1:] - X_te[:, 1:].mean(axis=0)

        modelo = _gbm(X_tr, y_tr, max_depth=profundidade)
        nivel = float(teste["log_vendas"].mean())
        previstos.append(np.exp(nivel + modelo.predict(X_te)))
        reais.append(teste["vendas_m2"].to_numpy(dtype=float))

    return _erro_pct(np.concatenate(reais), np.concatenate(previstos))


def _kfold_ape(df: pd.DataFrame, profundidade: int, n_estimators: int) -> np.ndarray:
    """Erro percentual absoluto fora da dobra, observação a observação.

    K-fold embaralhado sobre as linhas, na arena COMPLETA. Existe porque o LOSO
    não pode ver `loja × fluxo` — e é justamente esse o par que o valor de
    interação destaca. Aqui toda loja aparece no treino, então o par é
    observável. O preço está declarado: as 12 linhas de uma loja não são
    independentes, então este erro é otimista em nível. Todas as configurações
    correm exatamente as mesmas dobras, então a COMPARAÇÃO continua justa — e é
    só a comparação que se lê aqui.
    """
    X, y, _ = arena(df)
    reais = df["vendas_m2"].to_numpy(dtype=float)
    rng = np.random.default_rng(SEED)
    ordem = rng.permutation(len(y))

    previsto = np.empty(len(y), dtype=float)
    for dobra in np.array_split(ordem, N_FOLDS):
        treino = np.setdiff1d(ordem, dobra)
        modelo = _gbm(
            X[treino], y[treino], max_depth=profundidade, n_estimators=n_estimators
        )
        previsto[dobra] = np.exp(modelo.predict(X[dobra]))
    return np.abs(previsto - reais) / reais


def _bootstrap_da_diferenca(d: np.ndarray, lojas: pd.Series) -> tuple[float, float]:
    """p5/p95 da diferença média de APE, reamostrando LOJAS — não linhas."""
    rng = np.random.default_rng(SEED)
    grupos = [d[(lojas == loja).to_numpy()] for loja in sorted(lojas.unique())]
    medias = [
        float(np.concatenate(rng.choice(grupos, size=len(grupos), replace=True)).mean())
        for _ in range(400)
    ]
    return float(np.quantile(medias, 0.05)), float(np.quantile(medias, 0.95))


def ablacao_de_profundidade(df: pd.DataFrame) -> dict:
    """A medida de interação que não usa Shapley — e não sai do suporte dos dados.

    `max_depth=1` é um GBM aditivo puro: cada árvore olha um regressor só, então o
    modelo é uma soma de funções de uma variável e **não pode** representar
    interação. Se permitir profundidade maior não reduzir o erro fora da amostra,
    não havia interação a encontrar.

    Duas armadilhas, e as duas foram medidas em vez de supostas:

    1. **Orçamento não é forma.** Profundidade 2 não dá só interação, dá também
       mais capacidade por árvore. Comparar os dois braços com 300 árvores cada
       mede as duas coisas juntas. Aqui o braço aditivo recebe orçamento extra
       (`ORCAMENTOS_ADITIVO`) até parar de melhorar, e o ganho publicado é do
       melhor aditivo contra o melhor interativo. A diferença entre o ganho
       ingênuo e o ganho com orçamento casado está publicada: nesta base ela é a
       maior parte do efeito.
    2. **Diferença de MAE precisa de intervalo.** 0,2 p.p. sobre 120 linhas
       agrupadas em 10 lojas pode ser ruído de dobra. A diferença é reamostrada
       por loja, e o veredito exige que o intervalo não contenha zero.
    """
    grade = [(d, n) for d in PROFUNDIDADES_KFOLD for n in ORCAMENTOS]
    apes = {(d, n): _kfold_ape(df, d, n) for d, n in grade}
    mae = {chave: float(v.mean() * 100) for chave, v in apes.items()}

    melhor_aditivo = min((c for c in grade if c[0] == 1), key=lambda c: mae[c])
    melhor_interativo = min((c for c in grade if c[0] > 1), key=lambda c: mae[c])
    ganho = mae[melhor_aditivo] - mae[melhor_interativo]
    ganho_ingenuo = mae[(1, ORCAMENTOS[0])] - mae[(2, ORCAMENTOS[0])]

    diferenca = (apes[melhor_aditivo] - apes[melhor_interativo]) * 100
    p5, p95 = _bootstrap_da_diferenca(diferenca, df["loja"])
    compra = bool(ganho > EMPATE_PP and p5 > 0.0)

    X, y, _ = arena(df)
    loso = {str(d): _loso_por_profundidade(df, d)["mae_pct"] for d in PROFUNDIDADES}
    r2 = {
        str(d): round(
            float(_gbm(X, y, max_depth=d, n_estimators=ORCAMENTOS[0]).score(X, y)), 6
        )
        for d in PROFUNDIDADES
    }

    return {
        "protocolos": {
            "kfold_arena_completa": (
                f"{N_FOLDS} dobras embaralhadas sobre as 120 linhas, arena completa — "
                "cobre loja × fluxo. Erro otimista em nível (as linhas de uma loja não "
                "são independentes); só a comparação entre configurações se lê."
            ),
            "loso_mes_e_fluxo": (
                "leave-one-store-out, alvo within-loja, nível da loja retida — o mesmo "
                "de reports/validacao.json, para o número ser comparável linha a linha. "
                "Cobre mes × fluxo; não pode cobrir loja × fluxo, porque a loja retida "
                "não tem posição estimada."
            ),
        },
        "mae_pct_kfold_por_configuracao": {
            f"profundidade_{d}_arvores_{n}": round(mae[(d, n)], 3) for d, n in grade
        },
        "melhor_aditivo": {
            "profundidade": melhor_aditivo[0],
            "n_estimators": melhor_aditivo[1],
            "mae_pct": round(mae[melhor_aditivo], 3),
        },
        "melhor_interativo": {
            "profundidade": melhor_interativo[0],
            "n_estimators": melhor_interativo[1],
            "mae_pct": round(mae[melhor_interativo], 3),
        },
        "ganho_com_orcamento_casado_pp": round(ganho, 3),
        "ganho_ingenuo_mesmo_orcamento_pp": round(ganho_ingenuo, 3),
        "parcela_do_ganho_ingenuo_que_era_orcamento_pp": round(ganho_ingenuo - ganho, 3),
        "ic90_do_ganho_bootstrap_por_loja_pp": [round(p5, 3), round(p95, 3)],
        "corte_de_empate_pp": EMPATE_PP,
        "compra_alguma_coisa": compra,
        "mae_pct_loso_por_profundidade": loso,
        "r2_in_sample_por_profundidade": r2,
        "leitura": (
            f"Com o mesmo orçamento de {ORCAMENTOS[0]} árvores dos dois "
            f"lados, deixar o boosting interagir parece comprar "
            f"{ganho_ingenuo:+.3f} p.p. de MAE. Varrendo o orçamento nos dois braços e "
            f"comparando o melhor de cada um (aditivo com {melhor_aditivo[1]} árvores, "
            f"interativo com {melhor_interativo[1]}), o ganho vai para {ganho:+.3f} p.p.: "
            f"{ganho_ingenuo - ganho:+.3f} p.p. do 'ganho de interação' era orçamento de "
            f"árvores, não forma funcional. O que sobra tem intervalo "
            f"[{p5:+.3f}, {p95:+.3f}] p.p. reamostrando as 10 lojas, "
            + (
                "que não contém zero, e portanto é ganho."
                if p5 > 0
                else "que contém zero — não é distinguível de ruído de dobra."
            )
            + f" Enquanto isso o R² dentro da amostra sobe de {r2['1']:.4f} para "
            f"{max(r2.values()):.4f}: a flexibilidade aparece inteira dentro da amostra."
        ),
    }


# ------------------------------------------------------- 4. instabilidade medida

def _share_e_placebo(
    d: pd.DataFrame, rng: np.random.Generator, **kwargs
) -> tuple[float, float]:
    X, y, _ = arena(d)
    _, Phi = interacoes_shapley(_gbm(X, y, **kwargs).predict, X, X)
    return share_de_interacao(Phi), _share_placebo(d, X, rng, **kwargs)[0]


def bootstrap_do_excesso(
    base: pd.DataFrame, n_bootstrap: int
) -> tuple[np.ndarray, np.ndarray]:
    """`(shares observados, excessos sobre o placebo)` sob bootstrap por loja."""
    rng = np.random.default_rng(SEED)
    lojas = sorted(base["loja"].unique())
    por_loja = {loja: d for loja, d in base.groupby("loja")}

    observados, placebos = [], []
    for _ in range(n_bootstrap):
        pedacos = []
        for k, loja in enumerate(rng.choice(lojas, size=len(lojas), replace=True)):
            bloco = por_loja[loja].copy()
            bloco["loja"] = f"{loja}#{k}"      # cópias precisam de identidade própria
            pedacos.append(bloco)
        s, p = _share_e_placebo(pd.concat(pedacos, ignore_index=True), rng)
        observados.append(s)
        placebos.append(p)

    obs = np.asarray(observados, dtype=float)
    return obs, obs - np.asarray(placebos, dtype=float)


def instabilidade(df: pd.DataFrame, n_bootstrap: int = N_BOOTSTRAP) -> dict:
    """Quanto os números acima se mexem quando a amostra e a semente se mexem.

    Reamostragem **por loja**, não por linha: a loja é o cluster, as 12 linhas
    dela não são independentes, e um bootstrap de linhas devolveria um intervalo
    otimista pelo mesmo motivo que o IC clássico da elasticidade é otimista.

    O que é reamostrado é o EXCESSO sobre o placebo, não o share cru: o share cru
    carrega o piso do procedimento, e um intervalo em cima dele não responde à
    pergunta. Se o intervalo do excesso contém zero, não há interação detectada —
    e é assim que o veredito se decide, em vez de por um corte escolhido a dedo.
    """
    base = com_fluxo_within(df)
    observados, excesso = bootstrap_do_excesso(base, n_bootstrap)

    # A semente com os hiperparâmetros da validação. A intuição — e a primeira
    # versão deste arquivo — dizia que a amplitude seria zero, porque com
    # subsample=1.0 o `random_state` não sorteia amostra nenhuma. Está errado, e
    # o teste que exigia zero foi o que mostrou: o splitter da árvore consome o
    # gerador para percorrer as features, então empates de ganho são desfeitos em
    # ordem diferente e o ajuste se move. A amplitude vai publicada medida.
    sementes = np.random.default_rng(SEED)
    deterministas = [
        _share_e_placebo(base, sementes, random_state=s)[0] for s in range(N_SEMENTES)
    ]
    estocasticos = [
        _share_e_placebo(base, sementes, random_state=s, subsample=0.8)[0]
        for s in range(N_SEMENTES)
    ]

    # O ponto usa a MEDIANA de N_PLACEBO sorteios, igual ao `_bloco_de_arena`; um
    # sorteio só faria o `excesso_ponto` discordar do mesmo número publicado duas
    # seções acima, que é o defeito clássico de dois estimadores para uma quantidade.
    X_base, y_base, _ = arena(base)
    ponto_s = share_de_interacao(
        interacoes_shapley(_gbm(X_base, y_base).predict, X_base, X_base)[1]
    )
    ponto_p = float(
        np.median(
            _share_placebo(base, X_base, np.random.default_rng(SEED), draws=N_PLACEBO)
        )
    )
    p5, p95 = float(np.quantile(excesso, 0.05)), float(np.quantile(excesso, 0.95))
    cruza_zero = p5 <= 0.0 <= p95
    amplitude_sementes = float(max(deterministas) - min(deterministas))
    largura_bootstrap = float(
        np.quantile(observados, 0.95) - np.quantile(observados, 0.05)
    )

    return {
        "arena": "arena_fluxo_within (a que isola estrutura de redundância)",
        "bootstrap_por_loja": {
            "n_replicas": int(n_bootstrap),
            "unidade_reamostrada": "loja (10 clusters)",
            "share_observado_ponto": round(ponto_s, 6),
            "share_placebo_ponto": round(ponto_p, 6),
            "excesso_ponto": round(ponto_s - ponto_p, 6),
            "excesso_mediana": round(float(np.median(excesso)), 6),
            "excesso_p5": round(p5, 6),
            "excesso_p95": round(p95, 6),
            "excesso_desvio_padrao": round(float(excesso.std(ddof=1)), 6),
            "intervalo_do_excesso_contem_zero": bool(cruza_zero),
            "share_observado_p5": round(float(np.quantile(observados, 0.05)), 6),
            "share_observado_p95": round(float(np.quantile(observados, 0.95)), 6),
        },
        "sementes_com_os_hiperparametros_da_validacao": {
            "n_sementes": N_SEMENTES,
            "subsample": 1.0,
            "amplitude": round(amplitude_sementes, 6),
            "largura_p5_p95_do_bootstrap_por_loja": round(largura_bootstrap, 6),
            "fracao_da_incerteza_que_e_semente": round(
                amplitude_sementes / largura_bootstrap, 4
            )
            if largura_bootstrap > 0
            else None,
            "nota": (
                "com subsample=1.0 o `random_state` não sorteia amostra, e a suposição "
                "natural é que a amplitude seja zero. Não é: o splitter da árvore "
                "consome o gerador ao percorrer as features, então empates de ganho são "
                "desfeitos em ordem diferente e o ajuste se move. A amplitude está acima "
                "porque foi medida — a versão anterior deste arquivo AFIRMAVA zero, e o "
                "teste que exigia zero foi o que mostrou que estava errado. Comparada à "
                "largura do bootstrap por loja, a semente é a menor das duas fontes de "
                "instabilidade, e nenhuma das duas é desprezível."
            ),
        },
        "sementes_com_boosting_estocastico": {
            "n_sementes": N_SEMENTES,
            "subsample": 0.8,
            "mediana": round(float(np.median(estocasticos)), 6),
            "p5": round(float(np.quantile(estocasticos, 0.05)), 6),
            "p95": round(float(np.quantile(estocasticos, 0.95)), 6),
            "amplitude": round(float(max(estocasticos) - min(estocasticos)), 6),
        },
        "leitura": (
            f"O share observado de ponto é {ponto_s * 100:.1f}% e o do placebo "
            f"{ponto_p * 100:.1f}%; o excesso é {(ponto_s - ponto_p) * 100:.1f} p.p. "
            f"Reamostrando as 10 lojas com reposição, o excesso fica entre "
            f"{p5 * 100:.1f} e {p95 * 100:.1f} p.p. (p5–p95) — "
            + (
                "um intervalo que CONTÉM ZERO. Com 10 clusters e 120 linhas é isso que "
                "há para dizer: o excesso de interação sobre um mundo sem interação não "
                "é distinguível de zero."
                if cruza_zero
                else "um intervalo que NÃO contém zero, e isso é achado: há interação "
                "acima do piso do procedimento."
            )
            + f" O share cru sozinho varia de {np.quantile(observados, 0.05) * 100:.1f}% "
            f"a {np.quantile(observados, 0.95) * 100:.1f}%, o que dá a medida de quanto "
            "vale o terceiro dígito de um valor de interação neste regime amostral: nada."
        ),
    }


# -------------------------------------- 5. potência: quanto vale "não detectei"

def com_interacao_plantada(df: pd.DataFrame, tamanho: float = INTERACAO_PLANTADA) -> pd.DataFrame:
    """A MESMA base, com uma interação loja × fluxo colocada à mão.

    A elasticidade passa a variar linearmente com o tamanho da loja: a menor
    responde ao fluxo com `β − tamanho`, a maior com `β + tamanho`. Nada mais
    muda — nem o fluxo, nem o mês, nem o nível de cada loja, nem o ruído. É
    interação pura, sobre o desenho real (10 lojas, 12 meses, este fluxo).
    """
    out = df.copy()
    posicao = arena(df)[2]
    ordem = out["loja"].map(posicao).to_numpy(dtype=float)
    delta = tamanho * (ordem - ordem.mean()) / ordem.std()
    desvio = out.groupby("loja")["log_fluxo"].transform(lambda s: s - s.mean())
    out["log_vendas"] = out["log_vendas"] + delta * desvio.to_numpy(dtype=float)
    out["vendas_m2"] = np.exp(out["log_vendas"])
    return out


def calibracao_de_potencia(df: pd.DataFrame, n_bootstrap: int = 40) -> dict:
    """Cada detector acorda quando a interação existe? Sem isto, "não achei" é vazio.

    Um detector que não dispara nem sobre uma interação plantada e grosseira não
    está sustentando conclusão nenhuma — a ausência de detecção dele é ausência
    de potência, não ausência de estrutura. Este bloco existe porque a conclusão
    deste arquivo é uma NEGATIVA, e negativa sem potência medida é opinião.
    """
    plantada = com_interacao_plantada(df)

    def dispara(d: pd.DataFrame) -> dict:
        het = teste_de_inclinacoes_heterogeneas(d)
        ablacao = ablacao_de_profundidade(d)
        _, excesso = bootstrap_do_excesso(com_fluxo_within(d), n_bootstrap)
        p5 = float(np.quantile(excesso, 0.05))
        return {
            "excesso_de_interacao_sobre_placebo": {
                "acorda": bool(p5 > 0.0),
                "excesso_mediana": round(float(np.median(excesso)), 6),
                "excesso_p5": round(p5, 6),
            },
            "ablacao_de_profundidade": {
                "acorda": bool(ablacao["compra_alguma_coisa"]),
                "ganho_com_orcamento_casado_pp": ablacao["ganho_com_orcamento_casado_pp"],
                "ic90_pp": ablacao["ic90_do_ganho_bootstrap_por_loja_pp"],
            },
            "teste_f_de_inclinacoes": {
                "acorda": bool(het["rejeita_inclinacao_comum"]),
                "p_valor": het["p_valor"],
            },
        }

    com = dispara(plantada)
    com_potencia = [k for k, v in com.items() if v["acorda"]]
    sem_potencia = [k for k, v in com.items() if not v["acorda"]]

    return {
        "o_que_foi_plantado": (
            f"elasticidade variando ±{INTERACAO_PLANTADA:.2f} com o tamanho da loja — "
            "de ~0,5 na menor a ~1,4 na maior — sobre a MESMA base, mesmo fluxo, mesmo "
            "ruído. Interação pura e grosseira."
        ),
        "detectores_sobre_a_base_com_interacao_plantada": com,
        "com_potencia_demonstrada": com_potencia,
        "sem_potencia_demonstrada": sem_potencia,
        "leitura": (
            f"Com a interação plantada, acordam: {', '.join(com_potencia) or 'nenhum'}. "
            f"Não acordam: {', '.join(sem_potencia) or 'nenhum'}. "
            + (
                "A ablação de profundidade está entre os que não acordam, e isso é uma "
                "correção importante ao argumento barato: com n=120, um GBM de tocos "
                "com 300 árvores aproxima tão bem a interação plantada que o MAE fora da "
                "amostra não distingue. 'Profundidade maior não melhora' NÃO é evidência "
                "de que não há interação nesta base — é evidência de que este protocolo "
                "não a veria. O peso da conclusão fica no teste F, que acorda."
                if "ablacao_de_profundidade" in sem_potencia
                else "Todos os detectores usados têm potência demonstrada neste desenho."
            )
        ),
    }


# ------------------------------------------------ 6. GBM x coeficientes do linear

def _ordem_dos_dois(d: pd.DataFrame) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(ordem do linear saturado, ordem do GBM) sobre um painel qualquer."""
    mapa = {
        "efeito_fixo_loja": "loja_ordem",
        "efeito_fixo_mes_evento": "mes_num",
        "log_fluxo": "log_fluxo",
    }
    lin = decomposicao_analitica(smf.ols(FORMULA_SATURADA, data=d).fit())[
        "media_abs_phi_por_bloco"
    ]
    X, y, _ = arena(d)
    phi = valores_shapley(_gbm(X, y).predict, X, X)
    gbm = {
        FEATURES[i]: float(np.abs(phi[:, i]).mean()) for i in range(len(FEATURES))
    }
    return (
        tuple(sorted(mapa, key=lambda b: -lin[b])),
        tuple(sorted(mapa, key=lambda b: -gbm[mapa[b]])),
    )


def estabilidade_da_ordenacao(df: pd.DataFrame, n_reamostras: int = 60) -> dict:
    """A discordância de ordem se sustenta quando as 10 lojas são reamostradas?

    Ordem sobre 3 blocos com 10 clusters vira e mexe por acaso. Publicar
    "discordam" sem isto seria trocar a prosa sem número por uma comparação de
    posições sem número.
    """
    rng = np.random.default_rng(SEED)
    lojas = sorted(df["loja"].unique())
    por_loja = {loja: d for loja, d in df.groupby("loja")}

    concordancias, ordens_lin, ordens_gbm = [], [], []
    for _ in range(n_reamostras):
        pedacos = []
        for k, loja in enumerate(rng.choice(lojas, size=len(lojas), replace=True)):
            bloco = por_loja[loja].copy()
            bloco["loja"] = f"{loja}#{k}"
            pedacos.append(bloco)
        a, b = _ordem_dos_dois(pd.concat(pedacos, ignore_index=True))
        concordancias.append(a == b)
        ordens_lin.append(a)
        ordens_gbm.append(b)

    def moda(ordens: list[tuple[str, ...]]) -> tuple[list[str], float]:
        contagem: dict[tuple[str, ...], int] = {}
        for o in ordens:
            contagem[o] = contagem.get(o, 0) + 1
        melhor = max(contagem.items(), key=lambda t: t[1])
        return list(melhor[0]), melhor[1] / len(ordens)

    modal_lin, freq_lin = moda(ordens_lin)
    modal_gbm, freq_gbm = moda(ordens_gbm)
    return {
        "n_reamostras": int(n_reamostras),
        "fracao_de_reamostras_em_que_concordam": round(float(np.mean(concordancias)), 4),
        "ordem_modal_linear": modal_lin,
        "frequencia_da_ordem_modal_linear": round(freq_lin, 4),
        "ordem_modal_gbm": modal_gbm,
        "frequencia_da_ordem_modal_gbm": round(freq_gbm, 4),
    }


def ordenacao_gbm_versus_linear(
    bloco_gbm: dict, saturado: dict, condicional: dict, estabilidade: dict
) -> dict:
    """Os dois modelos concordam sobre quem importa?

    Se ordenarem os três blocos igual, é evidência a favor de ter entregue o
    linear: o boosting, livre de forma funcional, elege os mesmos regressores. Se
    discordarem, é achado.

    Comparação em pé de igualdade: mesmo alvo (`log_vendas`), mesmos três blocos,
    e o lado GBM lido da arena saturada, que é o análogo exato da fórmula linear.
    O lado linear vem da especificação SATURADA — a única que contém os três — e
    isso NÃO a reabilita para leitura causal: o coeficiente do fluxo ali está
    inflado por colinearidade (`models.por_que_nao_empilhar`, VIF em
    `reports/diagnosticos.json`). Ela entra aqui só para ordenar importância.
    """
    mapa = {
        "efeito_fixo_loja": "loja_ordem",
        "efeito_fixo_mes_evento": "mes_num",
        "log_fluxo": "log_fluxo",
    }
    lin = saturado["media_abs_phi_por_bloco"]
    gbm = bloco_gbm["arena_saturada"]["media_abs_phi"]

    tabela = {
        bloco: {
            "linear_media_abs_phi": lin[bloco],
            "gbm_media_abs_phi": gbm[feature],
        }
        for bloco, feature in mapa.items()
    }
    ordem_lin = [
        b for b, _ in sorted(tabela.items(), key=lambda t: -t[1]["linear_media_abs_phi"])
    ]
    ordem_gbm = [
        b for b, _ in sorted(tabela.items(), key=lambda t: -t[1]["gbm_media_abs_phi"])
    ]
    concordam = ordem_lin == ordem_gbm

    # Spearman à mão: são 3 pontos, não vale importar scipy para isto.
    pos_lin = {b: i for i, b in enumerate(ordem_lin)}
    pos_gbm = {b: i for i, b in enumerate(ordem_gbm)}
    d2 = sum((pos_lin[b] - pos_gbm[b]) ** 2 for b in tabela)
    n = len(tabela)
    rho = 1 - 6 * d2 / (n * (n**2 - 1))

    # Onde a discordância mora: os blocos que trocam de posição.
    trocaram = sorted({b for b in tabela if pos_lin[b] != pos_gbm[b]})
    ultimo_igual = ordem_lin[-1] == ordem_gbm[-1]
    freq = estabilidade["fracao_de_reamostras_em_que_concordam"]

    return {
        "por_bloco": tabela,
        "ordem_linear": ordem_lin,
        "ordem_gbm": ordem_gbm,
        "ordem_do_modelo_condicional_ENTREGUE": condicional["ordem_por_importancia"],
        "spearman_das_ordens": round(float(rho), 4),
        "concordam": bool(concordam),
        "blocos_que_trocam_de_posicao": trocaram,
        "estabilidade_da_ordenacao": estabilidade,
        "ressalva_da_especificacao": (
            "o lado linear usa a especificação saturada (a única com os três blocos). "
            "Ela continua NÃO sendo a entregue: o coeficiente do fluxo ali está inflado "
            "por colinearidade com o FE de mês, o que EMPURRA log_fluxo para cima nesta "
            "ordenação. A ordem do modelo condicional entregue está publicada ao lado "
            "para o leitor ver quanto disso é a especificação."
        ),
        "ressalva_da_escala": (
            "média|φ| não é comparável entre modelos em valor absoluto — o GBM "
            "regulariza e encolhe atribuição. O que se compara é a ORDEM, e é só ela "
            "que o veredito usa."
        ),
        "leitura": (
            (
                f"Os dois ordenam os três blocos igual ({' > '.join(ordem_lin)}), "
                "Spearman 1,0. O boosting está livre de forma funcional e elege os "
                "mesmos regressores na mesma ordem: é evidência a favor de ter entregue "
                "o linear, e é evidência independente do empate de MAE — dois modelos "
                "podem empatar em erro e discordar sobre de onde vem o sinal. Estes não "
                "discordam."
            )
            if concordam
            else (
                f"Os dois DISCORDAM: o linear ordena {' > '.join(ordem_lin)} e o GBM "
                f"ordena {' > '.join(ordem_gbm)} (Spearman {rho:.2f}), e reamostrando as "
                f"10 lojas eles concordam em {freq * 100:.0f}% das réplicas — a "
                "discordância não é acaso de uma amostra. É achado, e é preciso dizer o "
                f"que ele é e o que não é. A troca é entre {' e '.join(trocaram)}"
                + (
                    ", exatamente o par que compartilha informação: 63% da variância de "
                    "log(fluxo) é entre lojas, então parte do sinal pertence aos dois e "
                    "cada método a reparte do seu jeito — o MQO dá ao fluxo a variação "
                    "within e às dummies a between; Shapley divide o comum meio a meio. "
                    if set(trocaram) == {"efeito_fixo_loja", "log_fluxo"}
                    else ". "
                )
                + (
                    f"O bloco menos importante é {ordem_lin[-1]} nos dois, então a "
                    "discordância é sobre a ordem do topo, não sobre quem não importa. "
                    if ultimo_igual
                    else ""
                )
                + "O que NÃO se pode concluir daqui é que um dos dois esteja errado: "
                "importância SHAP não é efeito causal, e nenhum dos dois ordenamentos "
                "vem com intervalo — o do linear ao menos vem com IC nos coeficientes "
                "que o geram."
            )
        ),
    }
