"""Gera os três artefatos analíticos que ancoram o slide executivo.

Escreve ``reports/modelo_elasticidade.json``, ``reports/diagnostico_aluguel.json`` e
``reports/insights.json`` a partir de ``data/processed/fato_loja_mes.csv`` e do modelo
publicado em ``artifacts/models/`` — nenhum número do slide é digitado: quem quiser
auditar roda ``uv run python scripts/gera_relatorios_slide.py`` e compara.

O cenário de março traz dois estimadores deliberadamente separados:

* ``nowcast_oficial`` — o MESMO ``PredictionService.simulate`` servido pela API, pelo
  dashboard web e exportado para o Power BI. É o número operacional do slide.
* ``leitura_exploratoria_elasticidade`` — a elasticidade log-log com efeito fixo de
  loja. É análise descritiva de sazonalidade; responde outra pergunta e NÃO é o
  simulador. Fica publicada porque explica o mecanismo, com a divergência declarada.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from shopping_ai.modeling.service import PredictionRequest, PredictionService
from shopping_ai.settings import load_settings

ROOT = Path(__file__).resolve().parents[1]
FATO = ROOT / "data" / "processed" / "fato_loja_mes.csv"
FONTE = ROOT / "data" / "processed" / "_fonte.json"
REPORTS = ROOT / "reports"

MES_NOME = {
    1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril", 5: "Maio", 6: "Junho",
    7: "Julho", 8: "Agosto", 9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro",
}


def _round(value: float, digits: int = 4) -> float:
    return float(round(float(value), digits))


def _fonte_dos_dados() -> dict:
    fonte = json.loads(FONTE.read_text(encoding="utf-8"))
    digest = hashlib.sha256(FATO.read_bytes()).hexdigest()
    return {
        "rotulo": fonte["rotulo"],
        "arquivo_lido": "data/processed/fato_loja_mes.csv",
        "hash_tabela_analitica": f"sha256:{digest}",
        "hash_nota": (
            "sha256 do arquivo que esta camada leu. Distingue execuções mesmo sem o rótulo: "
            "base do empregador e substituto sintético geram tabelas diferentes, logo hashes "
            "diferentes."
        ),
        "declarado_por": "data/processed/_fonte.json (fundação), chave 'rotulo'",
        "origem": fonte["caminho"],
        "hash_origem": fonte["sha256"],
        "descricao": fonte["nota"],
        "descricao_por": "fundação, campo 'nota'",
        "linhas_conferidas": len(pd.read_csv(FATO)),
        "aviso_reproducao": (
            "uma reprodução pública roda sobre o substituto sintético e produz valores "
            "próximos, não idênticos"
        ),
        "gerado_por": "scripts/gera_relatorios_slide.py",
    }


def _cluster_ci(fit, cov_type: str | None, groups=None) -> list[float]:
    """IC 95% de log_fluxo como beta ± 1,96·EP (quantil normal, não t de Student)."""
    if cov_type is None:
        erro_padrao = fit.bse["log_fluxo"]
    else:
        robust = fit.get_robustcov_results(cov_type=cov_type, groups=groups)
        names = list(robust.model.exog_names)
        erro_padrao = robust.bse[names.index("log_fluxo")]
    beta = fit.params["log_fluxo"]
    return [_round(beta - 1.96 * erro_padrao), _round(beta + 1.96 * erro_padrao)]


def modelo_elasticidade(fato: pd.DataFrame) -> dict:
    frame = fato.assign(
        log_vendas=np.log(fato["vendas_m2"]), log_fluxo=np.log(fato["fluxo_mil"])
    )
    fit = smf.ols("log_vendas ~ C(loja) + log_fluxo", data=frame).fit()
    beta = fit.params["log_fluxo"]

    fit_mes = smf.ols("log_vendas ~ C(loja) + C(mes_num) + log_fluxo", data=frame).fit()

    def vif(formula: str) -> float:
        aux = smf.ols(formula, data=frame).fit()
        return _round(1.0 / (1.0 - aux.rsquared))

    corr_por_loja = {
        loja: _round(grupo["vendas_m2"].corr(grupo["fluxo_mil"]))
        for loja, grupo in frame.groupby("loja", sort=True)
    }
    corr_valores = sorted(corr_por_loja.values())

    validacao = _validacao_elasticidade(frame)

    return {
        "tipo": "log(vendas) ~ FE loja + log(fluxo)",
        "formula": "log_vendas ~ C(loja) + log_fluxo",
        "papel": (
            "análise exploratória do mecanismo sazonal. O número operacional de cenário é o "
            "conditional nowcast servido pela API (reports/insights.json, bloco "
            "'nowcast_oficial'); esta elasticidade não alimenta o simulador."
        ),
        "elasticidade": _round(beta),
        "interpretacao": (
            f"+1% de fluxo está associado a +{beta:.2f}% de vendas/m² na mesma loja. "
            "Praticamente unitária: o fluxo entra e gasta o de sempre."
        ),
        "ic95": _cluster_ci(fit, "cluster", frame["loja"]),
        "ic95_metodo": (
            f"erro-padrão agrupado por loja ({frame['loja'].nunique()} clusters), IC ±1,96·EP"
        ),
        "ic95_classico": _cluster_ci(fit, None),
        "ic95_cluster_mes": _cluster_ci(fit, "cluster", frame["mes_num"]),
        "ic95_ressalva": (
            "10 clusters é pouco; a variância agrupada é ela mesma viesada para baixo. Os três "
            "intervalos estão aqui de propósito — a conclusão (elasticidade próxima de 1) não "
            "muda entre eles. As duas dependências existem, e não são a mesma coisa. A serial "
            "dentro da loja é a que o agrupamento por loja absorve; a transversal dentro do mês "
            "— o fluxo é sinal do shopping, e num mesmo mês as lojas sobem e descem juntas — "
            "está ARGUMENTADA e não testada nesta base. Agrupando por mês o IC alarga e passa a "
            "incluir 1,0, o que reforça 'praticamente unitária'; o que não sobrevive é a "
            "precisão do IC por loja. O 'ic95_classico' supõe ausência das duas dependências — "
            "ele é estreito demais e está publicado como contraste, não como alternativa ao de "
            "manchete."
        ),
        "r2": _round(fit.rsquared),
        "n_obs": int(fit.nobs),
        "corr_por_loja": corr_por_loja,
        "corr_por_loja_faixa": [corr_valores[0], corr_valores[-1]],
        "corr_por_loja_nota": (
            "correlação de Pearson entre vendas_m2 e fluxo_mil dentro de cada loja, 12 pontos "
            "por loja. As 10 lojas ficam na mesma faixa estreita, então a elasticidade não vem "
            "de uma ou duas lojas puxando o ajuste."
        ),
        "aviso": (
            "não incluir FE de mês junto com log(fluxo): são colineares e a elasticidade infla "
            f"para ~{fit_mes.params['log_fluxo']:.2f}"
        ),
        "elasticidade_com_fe_mes": _round(fit_mes.params["log_fluxo"]),
        "elasticidade_com_fe_mes_r2": _round(fit_mes.rsquared, 3),
        "por_que_nao_empilhar": (
            "O fluxo é sinal sazonal do shopping — as lojas sobem e descem juntas. FE de mês e "
            "log(fluxo) medem quase a mesma coisa; com os dois no modelo o coeficiente do fluxo "
            "passa a absorver desvio idiossincrático. O modelo saturado ajusta melhor e informa "
            "pior."
        ),
        "vif_log_fluxo": vif("log_fluxo ~ C(loja)"),
        "vif_log_fluxo_com_fe_mes": vif("log_fluxo ~ C(loja) + C(mes_num)"),
        "vif_nota": (
            "Fator de inflação da variância de log(fluxo), 1/(1-R²) da regressão auxiliar "
            "contra os demais regressores. Corte usual: 10. É a medida da colinearidade que "
            "'por_que_nao_empilhar' afirma; recomputável rodando este gerador."
        ),
        "validacao": validacao,
        "fonte_dos_dados": _fonte_dos_dados(),
    }


def _validacao_elasticidade(frame: pd.DataFrame) -> dict:
    """Valida o uso preditivo da elasticidade com dois recortes deterministas."""
    from sklearn.ensemble import GradientBoostingRegressor

    def _loso_mae_pct(predicao_gbm: bool) -> float:
        erros = []
        for loja in frame["loja"].unique():
            treino = frame[frame["loja"] != loja]
            teste = frame[frame["loja"] == loja]
            alpha_treino = treino.groupby("loja")[["log_vendas", "log_fluxo"]].transform("mean")
            y = treino["log_vendas"] - alpha_treino["log_vendas"]
            x = treino["log_fluxo"] - alpha_treino["log_fluxo"]
            x_teste = teste["log_fluxo"] - teste["log_fluxo"].mean()
            if predicao_gbm:
                gbm = GradientBoostingRegressor(random_state=42)
                gbm.fit(x.to_frame("dx"), y)
                desvio = gbm.predict(x_teste.to_frame("dx"))
            else:
                beta = float(np.polyfit(x, y, 1)[0])
                desvio = beta * x_teste
            pred = np.exp(teste["log_vendas"].mean() + desvio)
            erros.extend(np.abs(pred - teste["vendas_m2"]) / teste["vendas_m2"])
        return _round(100 * float(np.mean(erros)), 3)

    def _expansiva_mae_pct() -> float:
        erros = []
        for mes in range(4, 13):
            treino = frame[frame["mes_num"] < mes]
            teste = frame[frame["mes_num"] == mes]
            fit = smf.ols("log_vendas ~ C(loja) + log_fluxo", data=treino).fit()
            pred = np.exp(fit.predict(teste))
            erros.extend(np.abs(pred - teste["vendas_m2"]) / teste["vendas_m2"])
        return _round(100 * float(np.mean(erros)), 3)

    linear = _loso_mae_pct(predicao_gbm=False)
    gbm = _loso_mae_pct(predicao_gbm=True)
    diferenca = _round(gbm - linear, 3)
    vencedor = "linear" if diferenca >= 0 else "gbm"
    return {
        "metodo": "leave-one-store-out",
        "metodo_ressalva": (
            "o nível da loja reservada (médias de log-vendas e log-fluxo da própria loja) é "
            "fornecido no teste; só a inclinação vem das outras nove lojas. O recorte valida a "
            "elasticidade transferida, não a previsão de uma loja totalmente desconhecida — "
            "essa pergunta é do cold start do notebook 03."
        ),
        "mae_pct": linear,
        "janela_expansiva_mae_pct": _expansiva_mae_pct(),
        "comparacao_gbm": (
            f"{vencedor} ganha por {abs(diferenca):.3f} p.p. de MAE "
            "(GBM seed 42 sobre a mesma variação within)"
        ),
        "detalhe": "recomputável por scripts/gera_relatorios_slide.py",
    }


def diagnostico_aluguel(fato: pd.DataFrame) -> dict:
    por_loja = fato.groupby("loja", sort=True)
    medias_aluguel = por_loja["aluguel_m2"].mean()
    sigma_entre = float(medias_aluguel.std(ddof=1))
    sigma_dentro = float(por_loja["aluguel_m2"].std(ddof=1).mean())

    grand = fato["aluguel_m2"].mean()
    ss_entre = float((por_loja.size() * (medias_aluguel - grand) ** 2).sum())
    ss_total = float(((fato["aluguel_m2"] - grand) ** 2).sum())

    razao_pct = (100 * medias_aluguel / por_loja["vendas_m2"].mean()).sort_values()
    razao_mensal = fato["aluguel_m2"] / fato["vendas_m2"]
    cv_por_loja = razao_mensal.groupby(fato["loja"]).apply(
        lambda serie: serie.std(ddof=1) / serie.mean()
    )

    aluguel_mensal = fato.groupby("mes_num", sort=True)["aluguel_m2"].mean()
    indice_mes = aluguel_mensal / aluguel_mensal.mean()
    h1 = float(indice_mes.loc[1:6].mean())
    h2 = float(indice_mes.loc[7:12].mean())

    def _within(coluna: str) -> pd.Series:
        return fato[coluna] - fato.groupby("loja")[coluna].transform("mean")

    def _within_sem_semestre(coluna: str) -> pd.Series:
        semestre = (fato["mes_num"] > 6).map({False: "h1", True: "h2"})
        celula = fato.groupby([fato["loja"], semestre])[coluna].transform("mean")
        return fato[coluna] - celula

    def _corr_media_por_loja(a: str, b: str) -> float:
        return _round(
            float(np.mean([grupo[a].corr(grupo[b]) for _, grupo in fato.groupby("loja")]))
        )

    corr_within = float(_within("vendas_m2").corr(_within("aluguel_m2")))
    corr_sem_semestre = float(
        _within_sem_semestre("vendas_m2").corr(_within_sem_semestre("aluguel_m2"))
    )

    return {
        "pergunta": "o aluguel pode ser usado como alavanca para aumentar as vendas?",
        "resposta": "não, e por três motivos independentes",
        "motivos": [
            {
                "motivo": "proxy de qualidade de loja",
                "sigma_entre_lojas": _round(sigma_entre),
                "sigma_dentro_da_loja": _round(sigma_dentro),
                "razao": _round(sigma_entre / sigma_dentro, 2),
                "share_variancia_entre_lojas": _round(ss_entre / ss_total),
                "share_variancia_nota": "SS_entre / SS_total, decomposição soma de quadrados",
                "leitura": (
                    f"o aluguel varia {sigma_entre / sigma_dentro:.1f}x mais entre lojas do que "
                    "dentro da loja. É um atributo de loja: identifica qual loja é, não o que "
                    "ela poderia fazer diferente. A correlação agrupada com vendas mede 'lojas "
                    "caras vendem mais', que é seleção, não efeito."
                ),
            },
            {
                "motivo": "razão aluguel/vendas estreita (compatível com aluguel percentual)",
                "aluguel_pct_vendas_por_loja": {
                    loja: _round(valor) for loja, valor in razao_pct.items()
                },
                "faixa_pct": [_round(razao_pct.iloc[0]), _round(razao_pct.iloc[-1])],
                "media_simples_das_lojas_pct": _round(float(razao_pct.mean())),
                "agregado_soma_aluguel_sobre_soma_vendas_pct": _round(
                    100 * float(fato["aluguel_m2"].sum() / fato["vendas_m2"].sum())
                ),
                "estimador_nota": (
                    "'media_simples_das_lojas_pct' é a média das 10 razões por loja, cada loja "
                    "pesando igual. 'agregado' soma R$/m² de aluguel e de vendas antes de "
                    "dividir, o que pesa cada loja pelo seu volume por m² — e, sem a área "
                    "(GLA), nenhum dos dois é a fração de aluguel do shopping em R$. Cite "
                    "sempre a faixa com o estimador ao lado."
                ),
                "cv_medio_da_razao_dentro_da_loja": _round(float(cv_por_loja.mean()), 3),
                "leitura": (
                    "a razão aluguel/vendas roda numa faixa estreita por loja — padrão "
                    "compatível com contrato de aluguel percentual, hipótese que a base não "
                    "permite verificar: não há cláusulas contratuais nos dados. Se valer, "
                    "'aluguel alto causa vendas altas' inverte a seta; no mínimo, regredir "
                    "vendas em aluguel aqui é regredir vendas em algo que acompanha as "
                    "próprias vendas."
                ),
            },
            {
                "motivo": "artefato de calendário (degrau único em julho)",
                "indice_aluguel_por_mes": {
                    str(mes): _round(valor) for mes, valor in indice_mes.items()
                },
                "h1_indice": _round(h1),
                "h2_indice": _round(h2),
                "degrau_pct": _round(100 * (h2 / h1 - 1)),
                "corr_within_demeanado": _round(corr_within),
                "corr_within_removendo_o_semestre": _round(corr_sem_semestre),
                "leitura": (
                    f"o aluguel dá um degrau único de +{100 * (h2 / h1 - 1):.2f}% em julho e "
                    "fica plano dos dois lados — padrão de reajuste em data fixa, não resposta "
                    "a desempenho. Como o segundo semestre também é o mais forte em vendas, o "
                    "degrau produz correlação sozinho. Tirando a média por loja E por "
                    f"semestre, a correlação within cai de {corr_within:.3f} para "
                    f"{corr_sem_semestre:.3f}: o que restava era o calendário."
                ),
            },
        ],
        "correlacoes": {
            "vendas_m2~aluguel_m2": {
                "agrupada": _round(float(fato["vendas_m2"].corr(fato["aluguel_m2"]))),
                "within_media_das_correlacoes_por_loja": _corr_media_por_loja(
                    "vendas_m2", "aluguel_m2"
                ),
                "within_demeanado": _round(corr_within),
            },
            "vendas_m2~fluxo_mil": {
                "agrupada": _round(float(fato["vendas_m2"].corr(fato["fluxo_mil"]))),
                "within_media_das_correlacoes_por_loja": _corr_media_por_loja(
                    "vendas_m2", "fluxo_mil"
                ),
                "within_demeanado": _round(
                    float(_within("vendas_m2").corr(_within("fluxo_mil")))
                ),
            },
            "estimadores": (
                "'within_media_das_correlacoes_por_loja' calcula uma correlação por loja e tira "
                "a média das 10 — cada loja pesa igual. 'within_demeanado' subtrai a média da "
                "loja de cada série e correlaciona tudo junto — lojas com mais variação pesam "
                "mais. Mesma conclusão, números diferentes; os dois estão aqui para que quem "
                "recomputar encontre o seu."
            ),
        },
        "conclusao": (
            "Os três motivos são independentes: mesmo que um caísse, os outros dois seguem de "
            "pé. O aluguel entra no PC1 agrupado porque marca qualidade de loja; nada aqui "
            "mostra que ele seja um botão que a operação possa girar para vender mais. O botão "
            "que existe nesses dados é o fluxo."
        ),
        "fonte_dos_dados": _fonte_dos_dados(),
    }


def _nowcast_oficial(settings) -> dict:
    """Roda o MESMO simulador servido pela API para +10% de fluxo em março."""
    service = PredictionService(settings)
    historico = pd.read_parquet(settings.gold_dir / "dashboard_metrics.parquet")
    marco = historico[historico["month_number"] == 3]
    linhas = []
    for registro in marco.to_dict(orient="records"):
        base = PredictionRequest(
            store_id=str(registro["store_id"]),
            month_number=3,
            rent_per_sqm=float(registro["rent_per_sqm"]),
            visitor_flow_thousands=float(registro["visitor_flow_thousands"]),
            event_name=str(registro["event_name"]),
        )
        cenario = base.model_copy(
            update={"visitor_flow_thousands": base.visitor_flow_thousands * 1.1}
        )
        resultado = service.simulate(base, cenario)
        linhas.append(
            {
                "loja": str(registro["store_name"]),
                "base": resultado.baseline.value,
                "cenario": resultado.scenario.value,
                "diferenca_abs": resultado.absolute_difference,
                "diferenca_pct": resultado.percentage_difference,
            }
        )
    quadro = pd.DataFrame(linhas).sort_values("loja")
    return {
        "estimador": (
            "PredictionService.simulate — o conditional nowcast servido em /simulations pela "
            "API, consumido pelo dashboard web e exportado para o Power BI em "
            "powerbi/dados_apoio/cenario_fluxo.csv. Mesmo código, mesmo número nas quatro "
            "superfícies."
        ),
        "cenario": "fluxo de março +10%, aluguel e categoria observados",
        "ganho_vendas_pct_media_das_lojas": _round(float(quadro["diferenca_pct"].mean()), 2),
        "ganho_vendas_pct_mediana": _round(float(quadro["diferenca_pct"].median()), 2),
        "ganho_vendas_pct_agregado": _round(
            100 * (float(quadro["cenario"].sum()) / float(quadro["base"].sum()) - 1), 2
        ),
        "ganho_r$_por_m2_medio": _round(float(quadro["diferenca_abs"].mean()), 2),
        "por_loja": {
            linha["loja"]: {
                "diferenca_pct": _round(linha["diferenca_pct"], 2),
                "diferenca_r$_por_m2": _round(linha["diferenca_abs"], 2),
            }
            for linha in quadro.to_dict(orient="records")
        },
    }


def insights(fato: pd.DataFrame) -> dict:
    settings = load_settings()
    mensal = fato.groupby("mes_num", sort=True).agg(
        vendas_m2_media=("vendas_m2", "mean"), fluxo_mil_medio=("fluxo_mil", "mean")
    )
    eventos = fato.groupby("mes_num")["evento"].first()
    media_vendas = float(mensal["vendas_m2_media"].mean())
    media_fluxo = float(mensal["fluxo_mil_medio"].mean())

    razao = fato["vendas_m2"] / fato["fluxo_mil"]
    razao_mensal = razao.groupby(fato["mes_num"]).mean()
    indice_razao_media = razao_mensal / razao_mensal.mean()
    razao_das_medias = mensal["vendas_m2_media"] / mensal["fluxo_mil_medio"]
    indice_razao_das_medias = razao_das_medias / razao_das_medias.mean()

    perfil = {}
    for mes in range(1, 13):
        perfil[str(mes)] = {
            "mes_nome": MES_NOME[mes],
            "evento": str(eventos.loc[mes]),
            "vendas_m2_media": _round(mensal.loc[mes, "vendas_m2_media"], 2),
            "fluxo_mil_medio": _round(mensal.loc[mes, "fluxo_mil_medio"], 3),
            "indice_vendas": _round(mensal.loc[mes, "vendas_m2_media"] / media_vendas),
            "indice_fluxo": _round(mensal.loc[mes, "fluxo_mil_medio"] / media_fluxo),
            "indice_vendas_por_visitante": _round(indice_razao_media.loc[mes]),
            "indice_vendas_por_visitante_razao_das_medias": _round(
                indice_razao_das_medias.loc[mes]
            ),
        }

    frame = fato.assign(
        log_vendas=np.log(fato["vendas_m2"]), log_fluxo=np.log(fato["fluxo_mil"])
    )
    beta = float(
        smf.ols("log_vendas ~ C(loja) + log_fluxo", data=frame).fit().params["log_fluxo"]
    )
    base_marco = perfil["3"]
    grade = []
    for lift in (5.0, 10.0, 15.0, 20.0):
        ganho = (1 + lift / 100) ** beta - 1
        projetada = base_marco["vendas_m2_media"] * (1 + ganho)
        grade.append(
            {
                "lift_fluxo_pct": lift,
                "ganho_vendas_pct": _round(100 * ganho, 2),
                "vendas_m2_projetada": _round(projetada, 2),
                "ganho_r$_por_m2": _round(projetada - base_marco["vendas_m2_media"], 2),
            }
        )

    marco_por_loja = fato[fato["mes_num"] == 3].set_index("loja")["vendas_m2"]
    ganho10 = (1.1**beta - 1)

    nowcast = _nowcast_oficial(settings)

    pivo = fato.pivot(index="mes_num", columns="loja", values="fluxo_mil")
    correlacoes_pares = pivo.corr().where(
        np.triu(np.ones(pivo.shape[1], dtype=bool), k=1)
    )
    pares = correlacoes_pares.stack()

    indices_vendas = {mes: perfil[str(mes)]["indice_vendas"] for mes in range(1, 13)}
    ordenado = sorted(indices_vendas, key=indices_vendas.get)

    return {
        "perfil_mensal": perfil,
        "eventos_trazem_gente_nao_ticket": {
            "achado": "eventos trazem gente, não ticket",
            "evidencia": {
                str(mes): {
                    "mes_nome": MES_NOME[mes],
                    "evento": perfil[str(mes)]["evento"],
                    "indice_vendas": perfil[str(mes)]["indice_vendas"],
                    "indice_fluxo": perfil[str(mes)]["indice_fluxo"],
                    "indice_vendas_por_visitante": perfil[str(mes)][
                        "indice_vendas_por_visitante"
                    ],
                }
                for mes in (9, 3, 11, 12, 1)
            },
            "picos_abaixo_da_media": {
                str(mes): perfil[str(mes)]["indice_vendas_por_visitante"]
                for mes in (11, 12)
                if perfil[str(mes)]["indice_vendas_por_visitante"] < 1
            },
            "leitura": (
                "Novembro e Dezembro são os dois maiores meses de vendas do ano "
                f"(+{100 * (indices_vendas[11] - 1):.2f}% e "
                f"+{100 * (indices_vendas[12] - 1):.2f}%) "
                "e mesmo assim têm vendas por visitante ABAIXO da média anual "
                f"({perfil['11']['indice_vendas_por_visitante']:.3f} e "
                f"{perfil['12']['indice_vendas_por_visitante']:.3f}). O pico vem do fluxo, não "
                "do ticket. Campanha de evento é máquina de tráfego; quem quiser ticket "
                "precisa de outra alavanca."
            ),
            "menor_vendas_por_visitante": {
                "mes": MES_NOME[
                    min(
                        range(1, 13),
                        key=lambda mes: perfil[str(mes)]["indice_vendas_por_visitante"],
                    )
                ],
                "indice": min(
                    perfil[str(mes)]["indice_vendas_por_visitante"] for mes in range(1, 13)
                ),
            },
            "por_que_isso_e_identificavel": (
                "É razão de duas colunas observadas, sem suposição de identificação. Já "
                "'impacto do Natal' não é identificável: os 12 eventos ocupam 12 meses "
                "distintos, então o efeito do Natal e o efeito de dezembro são o mesmo número "
                "e nenhum método os separa."
            ),
            "estimador": (
                "índice pela média das razões vendas/visitante por loja (cada loja pesa "
                "igual); a razão das médias está em perfil_mensal e muda só a 3ª casa"
            ),
        },
        "cenario_marco": {
            "cenario": "campanha de baixa temporada em março",
            "por_que_marco": (
                "único mês sem evento no calendário e o mais fraco do ano junto com janeiro: "
                f"vendas {100 * (indices_vendas[3] - 1):.1f}% e fluxo "
                f"{100 * (perfil['3']['indice_fluxo'] - 1):.1f}% contra a média anual. É o "
                "buraco que a operação pode atacar sem competir com um evento já existente."
            ),
            "nowcast_oficial": nowcast,
            "manchete": (
                f"+10% de fluxo em março ≈ +{nowcast['ganho_vendas_pct_media_das_lojas']:.1f}% "
                f"de vendas na média das lojas (mediana "
                f"+{nowcast['ganho_vendas_pct_mediana']:.1f}%), ou "
                f"+R$ {nowcast['ganho_r$_por_m2_medio']:.2f} por m² no mês — número do "
                "conditional nowcast, o mesmo servido pela API, pelo dashboard e pelo Power BI."
            ),
            "leitura_exploratoria_elasticidade": {
                "papel": (
                    "análise exploratória: elasticidade log-log com FE de loja sobre variação "
                    "sazonal. NÃO é o simulador operacional e produz ganho maior que o "
                    "nowcast; a divergência está declarada em 'divergencia_dos_estimadores'."
                ),
                "elasticidade_usada": _round(beta),
                "base_marco": {
                    "vendas_m2_media": base_marco["vendas_m2_media"],
                    "fluxo_mil_medio": base_marco["fluxo_mil_medio"],
                },
                "grade": grade,
                "ganho_r$_por_m2_por_loja_lift10": {
                    loja: _round(valor * ganho10, 2)
                    for loja, valor in marco_por_loja.sort_index().items()
                },
            },
            "divergencia_dos_estimadores": (
                "a elasticidade sazonal (≈0,93) responde 'como vendas e fluxo covariam ao "
                "longo do ano dentro da loja'; o nowcast condicional responde 'o que o modelo "
                "publicado prevê se o fluxo de março subir 10%, tudo o mais constante'. O "
                "segundo é o número operacional e o que o simulador entrega; o primeiro "
                "explica o mecanismo e tende a superestimar campanha, porque variação sazonal "
                "de fluxo carrega calendário junto."
            ),
            "ressalvas": [
                "é uma leitura do modelo condicional, não um efeito de campanha medido — não "
                "há verba de campanha nos dados, então nada aqui estima ROI",
                "converter R$/m² em R$ totais exige a área (GLA) de cada loja, que não está "
                "na base; por isso GLA encabeça a lista de dados que eu pediria",
                "supor que fluxo induzido por campanha gasta como fluxo observado é uma "
                "extrapolação, e o achado 'eventos trazem gente, não ticket' sugere que o "
                "ticket induzido tende a ser igual ou menor",
            ],
        },
        "extremos_do_ano": {
            "maior_vendas": {
                "mes": MES_NOME[ordenado[-1]],
                "evento": perfil[str(ordenado[-1])]["evento"],
                "indice_vendas": indices_vendas[ordenado[-1]],
            },
            "segundo_maior_vendas": {
                "mes": MES_NOME[ordenado[-2]],
                "evento": perfil[str(ordenado[-2])]["evento"],
                "indice_vendas": indices_vendas[ordenado[-2]],
            },
            "menor_vendas": {
                "mes": MES_NOME[ordenado[0]],
                "evento": perfil[str(ordenado[0])]["evento"],
                "indice_vendas": indices_vendas[ordenado[0]],
                "indice_fluxo": perfil[str(ordenado[0])]["indice_fluxo"],
            },
        },
        "fluxo_e_sinal_do_shopping": {
            "corr_minima_entre_lojas": _round(float(pares.min())),
            "corr_mediana_entre_lojas": _round(float(pares.median())),
            "n_pares": int(pares.size),
            "leitura": (
                "as 10 lojas sobem e descem juntas no fluxo — correlação mínima "
                f"{float(pares.min()):.3f} entre qualquer par. O fluxo é um sinal do shopping, "
                "não de cada loja. Consequência operacional: a alavanca de tráfego é do "
                "shopping, e é ela que sustenta o cenário de março. Consequência estatística: "
                "fluxo e mês são quase a mesma variável, e é por isso que os dois modelos "
                "ficam separados."
            ),
        },
        "fonte_dos_dados": _fonte_dos_dados(),
    }


def main() -> None:
    fato = pd.read_csv(FATO)
    saidas = {
        "modelo_elasticidade.json": modelo_elasticidade(fato),
        "diagnostico_aluguel.json": diagnostico_aluguel(fato),
        "insights.json": insights(fato),
    }
    REPORTS.mkdir(exist_ok=True)
    for nome, conteudo in saidas.items():
        caminho = REPORTS / nome
        caminho.write_text(
            json.dumps(conteudo, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(f"ok {caminho.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
