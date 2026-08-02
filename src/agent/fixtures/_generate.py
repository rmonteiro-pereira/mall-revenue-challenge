"""Regenerate the CH-3 fixtures.

These fixtures stand in for the CH-1 (`data/processed/*.csv`) and CH-2 (`reports/*.json`)
deliverables so that lane CH-3 can be built and tested before those land. They are
NOT measurements. See README.md in this directory.

Design rules:
  * No value is copied from `data/raw/`. Only dimension members (store names, the
    month -> event mapping) are mirrored, because those are calendar/dimension facts
    and are already published in `docs/CONTRATO.md`.
  * The monthly shape is anchored on the figures published in `docs/CONTRATO.md`
    (December +34.9%, November +22.5%, March -17.1% sales / -20.7% flow, the
    sales-per-visitor index, the July rent step, the rent-percentage range).
    Everything else is filled in plausibly and flagged.
  * The JSON fixtures are *fitted on the generated CSVs*, never hand-written, so the
    whole fixture set is mutually consistent and the demo arithmetic adds up.

Run:  python src/agent/fixtures/_generate.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SEED = 20260731

MESES = [
    (1, "Janeiro", "Férias de verão"),
    (2, "Fevereiro", "Carnaval"),
    (3, "Março", "Sem evento especial"),
    (4, "Abril", "Páscoa"),
    (5, "Maio", "Dia das Mães"),
    (6, "Junho", "Dia dos Namorados / Festas Juninas"),
    (7, "Julho", "Desconto de inverno"),
    (8, "Agosto", "Dia dos Pais"),
    (9, "Setembro", "Setembro de compras"),
    (10, "Outubro", "Dia das Crianças"),
    (11, "Novembro", "Black Friday"),
    (12, "Dezembro", "Natal"),
]

# Índice de vendas por mês (média anual = 1.0).
# Ancorado no CONTRATO: Jan 0.93, Mar -17.1%, Nov +22.5%, Dez +34.9%.
IDX_VENDAS = {
    1: 0.930, 2: 0.900, 3: 0.829, 4: 0.960, 5: 1.020, 6: 0.985,
    7: 0.940, 8: 0.915, 9: 0.975, 10: 0.972, 11: 1.225, 12: 1.349,
}

# Índice de vendas por visitante. Ancorado no CONTRATO para 1, 3, 9, 11, 12.
# "eventos trazem gente, não ticket" -> abaixo de 1.0 nos meses de pico.
IDX_VPV = {
    1: 0.892, 2: 1.015, 3: 1.043, 4: 1.005, 5: 1.010, 6: 0.995,
    7: 1.020, 8: 1.008, 9: 1.063, 10: 0.978, 11: 0.970, 12: 0.962,
}

# fluxo = vendas / vendas-por-visitante. Cai fora consistente com o CONTRATO
# (Março ~ -20.5% vs -20.7% medido).
IDX_FLUXO = {m: IDX_VENDAS[m] / IDX_VPV[m] for m in IDX_VENDAS}

# Degrau contratual de aluguel em julho: H1 0.9831, H2 1.0169 (+3.43%).
STEP_ALUGUEL = {m: (0.9831 if m <= 6 else 1.0169) for m in range(1, 13)}

# loja -> (vendas_m2 média anual, % de aluguel sobre vendas, fluxo_mil médio)
# Faixa de aluguel percentual ancorada no CONTRATO: 7.25% a 10.10%, média ~8.5%.
# Os fluxos médios foram calibrados por grid search para reproduzir as correlações
# publicadas no CONTRATO (ver CALIBRACAO abaixo): fluxo varia pouco entre lojas —
# é sinal do shopping, não da loja — com folga suficiente para a carga de 0.44 no PC1.
LOJAS = {
    "Joias Elegance":      (2200.0, 0.0725, 8.76),
    "Tech Center":         (1950.0, 0.0760, 9.22),
    "Moda Viva":           (1560.0, 0.0810, 8.24),
    "Casa & Estilo":       (1430.0, 0.0830, 9.39),
    "Beleza Pura":         (1300.0, 0.0845, 8.66),
    "Calçados Prime":      (1200.0, 0.0860, 8.45),
    "Esporte Total":       (1100.0, 0.0880, 7.98),
    "Sabor Gourmet":        (980.0, 0.0910, 10.85),
    "Brinquedo Mania":      (860.0, 0.0940, 7.45),
    "Livraria Horizonte":   (700.0, 0.1010, 7.53),
}

# Desvios do ruído multiplicativo, também calibrados contra o CONTRATO.
SD_FLUXO = 0.11   # choque mensal comum a vendas e fluxo (co-movimento dentro da loja)
SD_VPV = 0.008    # ruído idiossincrático de ticket
SD_ALUGUEL = 0.008

# Alvos do CONTRATO e o que esta fixture entrega (impresso por main()).
CALIBRACAO = {
    "corr_agrupada_vendas_aluguel": 0.856,
    "corr_agrupada_vendas_fluxo": 0.506,
    "corr_within_vendas_fluxo": 0.945,
    "elasticidade": 0.93,
    "pca_pc1_var": 0.71,
}


def build_fato(rng: np.random.Generator) -> pd.DataFrame:
    linhas = []
    for loja, (vendas_base, pct, fluxo_base) in LOJAS.items():
        aluguel_base = vendas_base * pct
        for mes_num, mes_nome, evento in MESES:
            # Ruído multiplicativo pequeno: o dado real é quase determinístico
            # (CONTRATO: log(vendas) ~ FE loja + FE mês dá R² 0.963).
            ruido_fluxo = float(rng.normal(1.0, SD_FLUXO))
            ruido_vpv = float(rng.normal(1.0, SD_VPV))
            ruido_aluguel = float(rng.normal(1.0, SD_ALUGUEL))

            fluxo = fluxo_base * IDX_FLUXO[mes_num] * ruido_fluxo
            # vendas seguem o fluxo (elasticidade < 1 cai fora do índice de VPV)
            vendas = vendas_base * IDX_FLUXO[mes_num] * ruido_fluxo * IDX_VPV[mes_num] * ruido_vpv
            aluguel = aluguel_base * STEP_ALUGUEL[mes_num] * ruido_aluguel

            linhas.append({
                "loja": loja,
                "mes_num": mes_num,
                "mes_nome": mes_nome,
                "evento": evento,
                "vendas_m2": round(vendas, 2),
                "aluguel_m2": round(aluguel, 2),
                "fluxo_mil": round(fluxo, 2),
            })
    return pd.DataFrame(linhas)


def build_dim_loja(fato: pd.DataFrame) -> pd.DataFrame:
    g = fato.groupby("loja", sort=False).agg(
        aluguel_m2_medio=("aluguel_m2", "mean"),
        vendas_m2_media=("vendas_m2", "mean"),
        fluxo_mil_medio=("fluxo_mil", "mean"),
    ).reset_index()
    g["aluguel_pct_vendas"] = 100.0 * g["aluguel_m2_medio"] / g["vendas_m2_media"]
    for c in ["aluguel_m2_medio", "vendas_m2_media", "fluxo_mil_medio", "aluguel_pct_vendas"]:
        g[c] = g[c].round(4)
    return g


def build_serie_mensal(fato: pd.DataFrame) -> pd.DataFrame:
    g = fato.groupby(["mes_num", "mes_nome", "evento"], sort=True).agg(
        vendas_m2_media=("vendas_m2", "mean"),
        fluxo_mil_medio=("fluxo_mil", "mean"),
    ).reset_index()
    g["vendas_por_visitante"] = g["vendas_m2_media"] / g["fluxo_mil_medio"]
    g["indice_vendas"] = g["vendas_m2_media"] / g["vendas_m2_media"].mean()
    g["indice_fluxo"] = g["fluxo_mil_medio"] / g["fluxo_mil_medio"].mean()
    for c in ["vendas_m2_media", "fluxo_mil_medio", "vendas_por_visitante",
              "indice_vendas", "indice_fluxo"]:
        g[c] = g[c].round(4)
    return g.sort_values("mes_num")


# --------------------------------------------------------------------------- #
# Ajustes (espelham o que a CH-2 entrega; aqui só para manter a fixture coerente)
# --------------------------------------------------------------------------- #

def _dummies(labels: list, ref) -> tuple[np.ndarray, list]:
    """Matriz de dummies com categoria de referência omitida."""
    niveis = [x for x in dict.fromkeys(labels) if x != ref]
    X = np.column_stack([[1.0 if l == n else 0.0 for l in labels] for n in niveis])
    return X, niveis


def _ols(X: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    n, k = X.shape
    sigma2 = float(resid @ resid) / (n - k)
    cov = sigma2 * np.linalg.pinv(X.T @ X)
    r2 = 1.0 - float(resid @ resid) / float(((y - y.mean()) ** 2).sum())
    return beta, cov, r2


def fit_modelo_sazonal(fato: pd.DataFrame) -> dict:
    """log(vendas) ~ FE loja + FE mês. Mês e evento são o mesmo regressor."""
    lojas = list(LOJAS)
    ref_loja = lojas[0]
    y = np.log(fato["vendas_m2"].to_numpy())

    Xl, niveis_loja = _dummies(fato["loja"].tolist(), ref_loja)
    Xm, niveis_mes = _dummies(fato["mes_num"].tolist(), 1)
    X = np.column_stack([np.ones(len(y)), Xl, Xm])

    beta, _, r2 = _ols(X, y)
    resid = y - X @ beta
    sigma = float(resid.std(ddof=X.shape[1]))

    n_l = len(niveis_loja)
    efeitos_loja = {ref_loja: 0.0}
    for nome, b in zip(niveis_loja, beta[1:1 + n_l]):
        efeitos_loja[nome] = round(float(b), 6)

    log_mes = {1: 0.0}
    for m, b in zip(niveis_mes, beta[1 + n_l:]):
        log_mes[int(m)] = float(b)
    mult = {m: float(np.exp(v)) for m, v in log_mes.items()}
    escala = float(np.mean(list(mult.values())))  # média anual = 1.0
    multiplicadores = {str(m): round(mult[m] / escala, 4) for m in sorted(mult)}

    mae = leave_one_store_out(fato, lojas)

    return {
        "_fixture": True,
        "_aviso": "VALORES DE FIXTURE — ajustados sobre dado sintético, não sobre a base do shopping.",
        "tipo": "log-linear FE loja + FE mes_evento",
        "r2_in_sample": round(r2, 4),
        "efeitos_loja": efeitos_loja,
        "multiplicadores_mes": multiplicadores,
        "residuo_sigma": round(sigma, 6),
        "validacao": {
            "metodo": "leave-one-store-out",
            "mae_pct": round(mae, 4),
            "o_que_e_testado": (
                "apenas a transferência do padrão sazonal entre lojas: o nível da loja "
                "retida vem da própria loja, só a forma dos 12 meses é estimada nas outras 9"
            ),
        },
        "nao_validavel": (
            "efeitos de mês vêm de 1 observação por mês; a projeção anual é extrapolação "
            "estruturada, não previsão validada"
        ),
    }


def leave_one_store_out(fato: pd.DataFrame, lojas: list) -> float:
    """Estima o padrão sazonal em 9 lojas, aplica na 10ª. MAPE em nível."""
    erros = []
    for held in lojas:
        treino = fato[fato["loja"] != held]
        teste = fato[fato["loja"] == held]

        y = np.log(treino["vendas_m2"].to_numpy())
        Xl, niveis_loja = _dummies(treino["loja"].tolist(), treino["loja"].iloc[0])
        Xm, niveis_mes = _dummies(treino["mes_num"].tolist(), 1)
        X = np.column_stack([np.ones(len(y)), Xl, Xm])
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)

        log_mes = {1: 0.0}
        for m, b in zip(niveis_mes, beta[1 + len(niveis_loja):]):
            log_mes[int(m)] = float(b)
        centro = float(np.mean(list(log_mes.values())))

        # nível da loja retida: média geométrica das suas próprias 12 observações
        nivel = float(np.log(teste["vendas_m2"].to_numpy()).mean())
        pred = np.array([np.exp(nivel + log_mes[int(m)] - centro) for m in teste["mes_num"]])
        obs = teste["vendas_m2"].to_numpy()
        erros.append(float(np.mean(np.abs(pred - obs) / obs)))
    return 100.0 * float(np.mean(erros))


def fit_modelo_elasticidade(fato: pd.DataFrame) -> dict:
    """log(vendas) ~ FE loja + log(fluxo). Sem FE de mês: são colineares."""
    y = np.log(fato["vendas_m2"].to_numpy())
    lf = np.log(fato["fluxo_mil"].to_numpy())
    Xl, _ = _dummies(fato["loja"].tolist(), list(LOJAS)[0])
    X = np.column_stack([np.ones(len(y)), Xl, lf])

    beta, cov, r2 = _ols(X, y)
    e = float(beta[-1])
    se = float(np.sqrt(cov[-1, -1]))
    ic = [round(e - 1.96 * se, 4), round(e + 1.96 * se, 4)]

    corr = {}
    for loja, g in fato.groupby("loja", sort=False):
        corr[loja] = round(float(np.corrcoef(
            np.log(g["vendas_m2"]), np.log(g["fluxo_mil"]))[0, 1]), 4)

    return {
        "_fixture": True,
        "_aviso": "VALORES DE FIXTURE — ajustados sobre dado sintético, não sobre a base do shopping.",
        "tipo": "log(vendas) ~ FE loja + log(fluxo)",
        "elasticidade": round(e, 4),
        "ic95": ic,
        "r2": round(r2, 4),
        "corr_por_loja": corr,
        "aviso": (
            "não incluir FE de mês junto com log(fluxo): são colineares e a elasticidade "
            "infla para ~1.36"
        ),
    }


def _pca(M: np.ndarray, nomes: list) -> dict:
    Z = (M - M.mean(axis=0)) / M.std(axis=0, ddof=1)
    C = np.corrcoef(Z, rowvar=False)
    vals, vecs = np.linalg.eigh(C)
    ordem = np.argsort(vals)[::-1]
    vals, vecs = vals[ordem], vecs[:, ordem]
    var = vals / vals.sum()
    pc1 = vecs[:, 0]
    if pc1[np.argmax(np.abs(pc1))] < 0:  # convenção de sinal
        pc1 = -pc1
    return {
        "var_explicada": [round(float(v), 4) for v in var],
        "cargas_pc1": {n: round(float(c), 4) for n, c in zip(nomes, pc1)},
    }


def fit_pca(fato: pd.DataFrame) -> dict:
    cols = ["vendas_m2", "aluguel_m2", "fluxo_mil"]
    agrupado = _pca(fato[cols].to_numpy(), cols)
    agrupado["interpretacao"] = "eixo de qualidade de loja"

    dem = fato.copy()
    for c in cols:
        dem[c] = dem[c] - dem.groupby("loja")[c].transform("mean")
    within = _pca(dem[cols].to_numpy(), cols)
    within["interpretacao"] = "eixo de co-movimento sazonal"

    return {
        "_fixture": True,
        "_aviso": "VALORES DE FIXTURE — ajustados sobre dado sintético, não sobre a base do shopping.",
        "agrupado": agrupado,
        "within": within,
    }


def build_model_card() -> dict:
    """Conteúdo do CONTRATO, verbatim. A CH-2 substitui pelo definitivo."""
    return {
        "_fixture": True,
        "_aviso": "VALORES DE FIXTURE — texto do CONTRATO; a análise entrega o definitivo.",
        "pode_afirmar": [
            "o ranking de lojas por vendas/m² e por aluguel percentual",
            "a forma da sazonalidade observada no ano: Dezembro e Novembro são os picos, Março é o vale",
            "que fluxo e vendas se movem juntos dentro de cada loja (elasticidade ~0.93)",
            "que o aluguel se comporta como atributo de loja, não como alavanca mensal",
            "que os eventos trazem visitantes, não ticket: vendas por visitante cai nos meses de pico",
        ],
        "nao_pode_afirmar": [
            {
                "claim": "impacto isolado do Natal",
                "motivo": "evento e mês são perfeitamente colineares — 12 eventos para 12 meses",
            },
            {
                "claim": "efeito causal do aluguel",
                "motivo": (
                    "proxy de qualidade de loja, aluguel percentual (~8.5% das vendas, logo "
                    "causalidade inversa), e degrau contratual de +3.43% em julho"
                ),
            },
            {
                "claim": "acurácia de previsão fora da amostra",
                "motivo": "um único ciclo sazonal, sem ano de holdout",
            },
            {
                "claim": "fluxo total de visitantes do shopping",
                "motivo": (
                    "'Fluxo de Visitantes (mil)' é por loja; somar as 10 conta a mesma pessoa "
                    "várias vezes"
                ),
            },
        ],
        "dados_que_eu_pediria": [
            "área (GLA) por loja",
            "2+ anos",
            "granularidade semanal",
            "fluxo de entrada do shopping vs fluxo de loja",
            "verba de campanha",
        ],
    }


def main() -> None:
    rng = np.random.default_rng(SEED)
    fato = build_fato(rng)

    fato.to_csv(HERE / "fato_loja_mes.csv", index=False, encoding="utf-8")
    build_dim_loja(fato).to_csv(HERE / "dim_loja.csv", index=False, encoding="utf-8")
    build_serie_mensal(fato).to_csv(HERE / "serie_mensal.csv", index=False, encoding="utf-8")

    saidas = {
        "modelo_sazonal.json": fit_modelo_sazonal(fato),
        "modelo_elasticidade.json": fit_modelo_elasticidade(fato),
        "pca.json": fit_pca(fato),
        "model_card.json": build_model_card(),
    }
    for nome, payload in saidas.items():
        (HERE / nome).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    print(f"fato_loja_mes.csv: {len(fato)} linhas, {fato['loja'].nunique()} lojas, "
          f"{fato['mes_num'].nunique()} meses, {int(fato.isna().sum().sum())} nulos")
    print(f"sazonal   R²={saidas['modelo_sazonal.json']['r2_in_sample']} "
          f"LOSO MAE={saidas['modelo_sazonal.json']['validacao']['mae_pct']}%")
    print(f"elast.    e={saidas['modelo_elasticidade.json']['elasticidade']} "
          f"IC95={saidas['modelo_elasticidade.json']['ic95']} "
          f"R²={saidas['modelo_elasticidade.json']['r2']}")
    print(f"pca       agrupado={saidas['pca.json']['agrupado']['var_explicada']} "
          f"cargas={saidas['pca.json']['agrupado']['cargas_pc1']}")
    print(f"pca       within={saidas['pca.json']['within']['var_explicada']}")

    # Quão perto a fixture chegou dos fatos publicados no CONTRATO.
    obtido = {
        "corr_agrupada_vendas_aluguel": fato["vendas_m2"].corr(fato["aluguel_m2"]),
        "corr_agrupada_vendas_fluxo": fato["vendas_m2"].corr(fato["fluxo_mil"]),
        "corr_within_vendas_fluxo": float(np.mean(
            [g["vendas_m2"].corr(g["fluxo_mil"]) for _, g in fato.groupby("loja")])),
        "elasticidade": saidas["modelo_elasticidade.json"]["elasticidade"],
        "pca_pc1_var": saidas["pca.json"]["agrupado"]["var_explicada"][0],
    }
    print("\naderência ao CONTRATO (fixture vs medido):")
    for k, alvo in CALIBRACAO.items():
        print(f"  {k:32s} fixture={obtido[k]:.3f}  contrato={alvo:.3f}  "
              f"delta={obtido[k] - alvo:+.3f}")


if __name__ == "__main__":
    main()
