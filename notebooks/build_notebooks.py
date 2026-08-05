"""Generate the three reviewable analytical notebooks.

The notebooks are generated from Python so their sources remain reviewable. Run this
file and then execute the notebooks in order before publishing them with outputs.
"""

from __future__ import annotations

import os
from pathlib import Path

import nbformat as nbf

ROOT = Path(__file__).resolve().parent
ONLY_NOTEBOOK = os.getenv("SHOPPING_NOTEBOOK")


def notebook(name: str, cells: list[tuple[str, str]]) -> None:
    if ONLY_NOTEBOOK and name != ONLY_NOTEBOOK:
        return
    built = []
    for index, (kind, source) in enumerate(cells):
        cell = (
            nbf.v4.new_markdown_cell(source.strip())
            if kind == "md"
            else nbf.v4.new_code_cell(source.strip())
        )
        cell["id"] = f"{name.replace('_', '-')}-{index:02d}"
        built.append(cell)
    document = nbf.v4.new_notebook(cells=built)
    document.metadata.update(
        {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.12"},
        }
    )
    nbf.write(document, ROOT / f"{name}.ipynb")


SETUP = """
import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from shopping_ai.settings import load_settings

warnings.filterwarnings("ignore", category=FutureWarning)
pd.set_option("display.max_columns", 30)
pd.set_option("display.float_format", lambda value: f"{value:,.4f}")
plt.rcParams.update({
    "figure.figsize": (10, 4.5), "axes.grid": True, "grid.alpha": .22,
    "axes.spines.top": False, "axes.spines.right": False, "font.size": 10,
})
settings = load_settings()
silver = pd.read_parquet(settings.silver_dir / "shopping_clean.parquet")
print(f"Base Silver: {silver.shape[0]} linhas × {silver.shape[1]} colunas")
print(f"Período: {silver.month_name.iloc[0]}–{silver.month_name.iloc[-1]} | "
      f"{silver.store_id.nunique()} lojas | {silver.month_number.nunique()} meses")
silver.head()
"""


notebook(
    "01_eda",
    [
        (
            "md",
            """
# 01 — Análise exploratória e diagnósticos

Este notebook investiga a estrutura real do painel antes da modelagem. Ele separa variação
**entre lojas** de variação **dentro da mesma loja**, compara segmentos comerciais, mede relações
em diferenças mensais e testa com RMSE se o fluxo defasado acrescenta sinal preditivo.

As conclusões são descritivas. Com apenas um ciclo anual, associação não deve ser apresentada
como causalidade nem como validação temporal de longo prazo.
""",
        ),
        ("code", SETUP),
        (
            "md",
            """
## 1. Integridade e cobertura

O painel precisa ter exatamente uma observação por loja/mês. Nulos, duplicatas ou meses ausentes
mudariam tanto as agregações como os folds de validação.
""",
        ),
        (
            "code",
            """
coverage = pd.DataFrame({
    "métrica": ["linhas", "lojas", "meses", "nulos", "duplicatas loja/mês", "eventos"],
    "valor": [len(silver), silver.store_id.nunique(), silver.month_number.nunique(),
              int(silver.isna().sum().sum()),
              int(silver.duplicated(["store_id", "month_number"]).sum()),
              silver.event_name.nunique()],
})
display(coverage)
display(silver.groupby("store_name").size().rename("meses_observados").to_frame())
""",
        ),
        (
            "md",
            """
## 2. Distribuições e valores extremos

Histogramas mostram a forma marginal; boxplots mostram assimetria e pontos distantes. Um ponto
extremo não é removido automaticamente: primeiro é necessário verificar se ele é erro ou sinal.
""",
        ),
        (
            "code",
            """
numeric = ["sales_per_sqm", "rent_per_sqm", "visitor_flow_thousands"]
labels = {"sales_per_sqm": "Vendas/m²", "rent_per_sqm": "Aluguel/m²",
          "visitor_flow_thousands": "Fluxo (mil)"}
display(silver[numeric].describe(percentiles=[.05, .25, .5, .75, .95]).T)

fig, axes = plt.subplots(2, 3, figsize=(14, 7))
for column, top, bottom in zip(numeric, axes[0], axes[1], strict=True):
    top.hist(silver[column], bins=14, color="#139f9d", edgecolor="white")
    top.set_title(labels[column]); top.set_ylabel("observações")
    bottom.boxplot(silver[column], vert=False, patch_artist=True,
                   boxprops={"facecolor": "#17477d", "alpha": .8})
    bottom.set_xlabel(labels[column])
fig.suptitle("Distribuições das variáveis numéricas", fontweight="bold")
plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 3. Categorias de loja, vendas e aluguel

As categorias abaixo foram criadas manualmente a partir dos nomes das dez lojas. Elas são uma
hipótese exploratória, não um cadastro oficial. Os boxplots usam os doze meses de cada loja;
portanto, grupos com poucas lojas — especialmente Alimentação — não permitem generalizar o
resultado para todo o segmento.
""",
        ),
        (
            "code",
            """
store_categories = {
    "Beleza Pura": "Moda e cuidados",
    "Calçados Prime": "Moda e cuidados",
    "Joias Elegance": "Moda e cuidados",
    "Moda Viva": "Moda e cuidados",
    "Casa & Estilo": "Casa e tecnologia",
    "Tech Center": "Casa e tecnologia",
    "Brinquedo Mania": "Lazer e esportes",
    "Esporte Total": "Lazer e esportes",
    "Livraria Horizonte": "Lazer e esportes",
    "Sabor Gourmet": "Alimentação",
}
category_order = ["Moda e cuidados", "Casa e tecnologia", "Lazer e esportes", "Alimentação"]
segmented = silver.assign(store_category=silver.store_name.map(store_categories))
assert segmented.store_category.notna().all(), "Existe loja sem categoria manual"
category_sizes = (
    segmented[["store_name", "store_category"]].drop_duplicates()
    .groupby("store_category").size().reindex(category_order).rename("n_lojas")
)
display(category_sizes.to_frame())

colors = dict(zip(category_order, ["#17477d", "#0a9f9e", "#d68b28", "#77539a"], strict=True))
fig, axes = plt.subplots(1, 3, figsize=(17, 5))
for category in category_order:
    group = segmented[segmented.store_category == category]
    axes[0].scatter(group.rent_per_sqm, group.sales_per_sqm, s=30, alpha=.70,
                    color=colors[category], label=category)
axes[0].set(xlabel="Aluguel/m²", ylabel="Vendas/m²",
            title="Vendas/m² × aluguel/m²")
axes[0].legend(fontsize=8)

sales_boxes = [segmented.loc[segmented.store_category == category, "sales_per_sqm"]
               for category in category_order]
flow_boxes = [segmented.loc[segmented.store_category == category, "visitor_flow_thousands"]
              for category in category_order]
axes[1].boxplot(sales_boxes, tick_labels=category_order, patch_artist=True)
axes[1].set(title="Vendas/m² por categoria", ylabel="Vendas/m²")
axes[2].boxplot(flow_boxes, tick_labels=category_order, patch_artist=True)
axes[2].set(title="Fluxo por categoria", ylabel="Fluxo (mil)")
for ax in axes[1:]:
    ax.tick_params(axis="x", rotation=25)
fig.suptitle("Segmentação exploratória das lojas", fontweight="bold")
plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 4. Sazonalidade e confundimento mês–evento

Cada evento aparece em um único mês e cada mês tem um único evento. Portanto, não existe variação
na base que permita separar “efeito do evento” de “efeito do mês”. Podemos descrever novembro e
Black Friday juntos; não podemos atribuir causalmente a diferença à campanha.
""",
        ),
        (
            "code",
            """
pairs = (
    silver[["month_number", "month_name", "event_name"]]
    .drop_duplicates()
    .sort_values("month_number")
)
confounded = len(pairs) == silver.month_number.nunique() == silver.event_name.nunique()
print(f"Confundimento perfeito mês–evento: {confounded}")
display(pairs)

monthly = silver.groupby(["month_number", "month_name"], sort=True).agg(
    vendas=("sales_per_sqm", "mean"), fluxo=("visitor_flow_thousands", "mean"),
    aluguel=("rent_per_sqm", "mean"),
).reset_index()
monthly["indice_vendas"] = 100 * monthly.vendas / monthly.vendas.mean()
monthly["indice_fluxo"] = 100 * monthly.fluxo / monthly.fluxo.mean()
fig, ax = plt.subplots(figsize=(12, 4.5))
ax.plot(monthly.month_name, monthly.indice_vendas, marker="o", lw=2.4,
        color="#123f94", label="Vendas/m²")
ax.plot(monthly.month_name, monthly.indice_fluxo, marker="s", lw=2.2,
        color="#0a9f9e", label="Fluxo")
ax.axhline(100, color="gray", ls="--", lw=1)
ax.set_ylabel("índice (média anual = 100)"); ax.tick_params(axis="x", rotation=35)
ax.set_title("Sazonalidade observada: fluxo e vendas caminham juntos")
ax.legend(); plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 5. Entre lojas × dentro da loja: heterogeneidade e agregação

A correlação agrupada mistura dois mecanismos: diferenças permanentes entre lojas e mudanças
mensais dentro de cada loja. Centralizar cada variável pela média da própria loja remove o primeiro
mecanismo e revela a relação *within*.
""",
        ),
        (
            "code",
            """
within = silver.copy()
for column in numeric:
    within[column] = silver[column] - silver.groupby("store_id")[column].transform("mean")

rows = []
for predictor in ["rent_per_sqm", "visitor_flow_thousands"]:
    per_store = silver.groupby("store_id").apply(
        lambda group: group.sales_per_sqm.corr(group[predictor]), include_groups=False
    )
    rows.append({
        "relação": f"vendas × {labels[predictor]}",
        "pooled": silver.sales_per_sqm.corr(silver[predictor]),
        "média das correlações por loja": per_store.mean(),
        "within (demeaned)": within.sales_per_sqm.corr(within[predictor]),
    })
corr_regimes = pd.DataFrame(rows)
display(corr_regimes.style.format(precision=3))

fig, axes = plt.subplots(1, 2, figsize=(14, 5))
for store, group in silver.groupby("store_name"):
    axes[0].scatter(group.visitor_flow_thousands, group.sales_per_sqm, s=24, alpha=.72, label=store)
axes[0].set(xlabel="Fluxo (mil)", ylabel="Vendas/m²", title="Agrupado: lojas em níveis diferentes")
axes[0].legend(fontsize=6, ncol=2)
axes[1].scatter(within.visitor_flow_thousands, within.sales_per_sqm, color="#0a9f9e", alpha=.8)
slope, intercept = np.polyfit(within.visitor_flow_thousands, within.sales_per_sqm, 1)
xline = np.linspace(within.visitor_flow_thousands.min(), within.visitor_flow_thousands.max(), 100)
axes[1].plot(xline, intercept + slope * xline, color="#123f94", lw=2)
axes[1].axhline(0, color="gray", lw=.8); axes[1].axvline(0, color="gray", lw=.8)
axes[1].set(xlabel="Fluxo − média da loja", ylabel="Vendas/m² − média da loja",
            title="Within: efeito fixo da loja removido")
fig.suptitle("A agregação atenua a relação fluxo–vendas", fontweight="bold")
plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 6. O degrau do aluguel como indicador

O salto comum em julho pode ser representado por `rent_increased`, igual a 1 após o reajuste. Isso
é mais interpretável do que uma decomposição de variância, mas o indicador coincide com o segundo
semestre: qualquer diferença de vendas também pode refletir sazonalidade. Sua utilidade deve ser
decidida por erro fora da amostra, não por interpretação causal.
""",
        ),
        (
            "code",
            """
rent_frame = silver.assign(rent_increased=(silver.month_number >= 7).astype("int8"))
rent_summary = rent_frame.groupby("rent_increased").agg(
    observações=("store_id", "size"),
    aluguel_médio=("rent_per_sqm", "mean"),
    vendas_médias=("sales_per_sqm", "mean"),
    fluxo_médio=("visitor_flow_thousands", "mean"),
)
display(rent_summary.style.format(precision=2))
before = rent_summary.loc[0, "aluguel_médio"]
after = rent_summary.loc[1, "aluguel_médio"]
print(f"Mudança média do aluguel antes → após julho: {100 * (after / before - 1):+.2f}%")
fig, ax = plt.subplots(figsize=(11, 4))
ax.step(monthly.month_name, monthly.aluguel, where="mid", color="#77539a", lw=2.5)
ax.axvline(5.5, color="#c84949", ls="--", label="rent_increased = 1")
ax.set_ylabel("Aluguel/m² médio"); ax.tick_params(axis="x", rotation=35)
ax.set_title("Aluguel/m²: indicador compacto para o reajuste comum")
ax.legend(); plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 7. Correlação entre as variações de fluxo e vendas

Correlacionar os níveis de séries que variam juntas ao longo do ano pode produzir relação espúria.
Por isso calculamos `delta = valor(t) − valor(t−1)` dentro de cada loja. A diferença mensal remove
o nível persistente da loja e concentra a análise nas mudanças; com onze diferenças por loja, a
estimativa ainda é exploratória.
""",
        ),
        (
            "code",
            """
panel = silver.sort_values(["store_id", "month_number"]).copy()
panel["delta_sales"] = panel.groupby("store_id").sales_per_sqm.diff()
panel["delta_flow"] = panel.groupby("store_id").visitor_flow_thousands.diff()
panel["delta_rent"] = panel.groupby("store_id").rent_per_sqm.diff()
deltas = panel.dropna(subset=["delta_sales", "delta_flow", "delta_rent"])
per_store_delta = deltas.groupby("store_id").apply(
    lambda group: group.delta_sales.corr(group.delta_flow), include_groups=False
)
delta_summary = pd.DataFrame({
    "relação": ["vendas × fluxo", "vendas × aluguel"],
    "correlação nos níveis": [silver.sales_per_sqm.corr(silver.visitor_flow_thousands),
                              silver.sales_per_sqm.corr(silver.rent_per_sqm)],
    "correlação dos deltas": [deltas.delta_sales.corr(deltas.delta_flow),
                              deltas.delta_sales.corr(deltas.delta_rent)],
})
display(delta_summary.style.format(precision=3))
print(f"Delta vendas × delta fluxo — média das correlações por loja: {per_store_delta.mean():.3f}")

fig, ax = plt.subplots(figsize=(8, 5))
ax.scatter(deltas.delta_flow, deltas.delta_sales, color="#0a9f9e", alpha=.72)
slope, intercept = np.polyfit(deltas.delta_flow, deltas.delta_sales, 1)
xline = np.linspace(deltas.delta_flow.min(), deltas.delta_flow.max(), 100)
ax.plot(xline, intercept + slope * xline, color="#123f94", lw=2)
ax.axhline(0, color="gray", lw=.8); ax.axvline(0, color="gray", lw=.8)
ax.set(xlabel="Δ fluxo (mil)", ylabel="Δ vendas/m²",
       title="Co-movimento mensal após diferenciar as séries")
plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 8. Co-movimento do fluxo entre lojas em diferenças

Para evitar que um padrão anual comum infle a correlação, a comparação entre lojas também usa
`Δ fluxo`. Se as mudanças mensais continuam sincronizadas, o sinal é mais compatível com tráfego
comum do shopping do que com choques independentes em cada loja.
""",
        ),
        (
            "code",
            """
pivot_flow = silver.pivot(
    index="month_number", columns="store_name", values="visitor_flow_thousands"
)
delta_flow_by_store = pivot_flow.diff().dropna()
flow_corr = delta_flow_by_store.corr()
upper = flow_corr.where(np.triu(np.ones(flow_corr.shape), 1).astype(bool)).stack()
print(
    f"Correlação dos deltas entre lojas — mínimo: {upper.min():.3f}, "
    f"mediana: {upper.median():.3f}, máximo: {upper.max():.3f}"
)
fig, ax = plt.subplots(figsize=(8, 6.5))
image = ax.imshow(flow_corr, cmap="RdBu_r", vmin=-1, vmax=1)
ax.set_xticks(range(len(flow_corr)), flow_corr.columns, rotation=55, ha="right", fontsize=8)
ax.set_yticks(range(len(flow_corr)), flow_corr.index, fontsize=8)
ax.set_title("Correlação de Δ fluxo mensal entre lojas")
plt.colorbar(image, ax=ax, fraction=.046); plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 9. O fluxo do mês anterior ajuda a prever vendas?

Criamos `flow_lag1` e comparamos três regressões em validação temporal expansiva: efeito de loja,
efeito de loja mais vendas anteriores, e a mesma base acrescida do fluxo anterior. Para cada mês
de abril a setembro, o treino usa somente meses anteriores. A comparação relevante é o RMSE; não
há teste de normalidade porque o objetivo aqui é previsão, não inferência sobre coeficientes.
""",
        ),
        (
            "code",
            """
from sklearn.linear_model import LinearRegression

panel["sales_lag1"] = panel.groupby("store_id").sales_per_sqm.shift(1)
panel["flow_lag1"] = panel.groupby("store_id").visitor_flow_thousands.shift(1)
model_frame = panel.dropna(subset=["sales_lag1", "flow_lag1"]).copy()
specifications = {
    "loja": [],
    "loja + vendas_lag1": ["sales_lag1"],
    "loja + vendas_lag1 + fluxo_lag1": ["sales_lag1", "flow_lag1"],
}

def regression_design(frame, numeric_columns):
    encoded_store = pd.get_dummies(frame.store_id, prefix="loja", dtype=float)
    return pd.concat([encoded_store, frame[numeric_columns].astype(float)], axis=1)

prediction_rows = []
for test_month in range(4, 10):
    train = model_frame[model_frame.month_number < test_month]
    test = model_frame[model_frame.month_number == test_month]
    for model_name, model_features in specifications.items():
        x_train = regression_design(train, model_features)
        x_test = regression_design(test, model_features).reindex(
            columns=x_train.columns, fill_value=0
        )
        fitted = LinearRegression().fit(x_train, train.sales_per_sqm)
        predicted = fitted.predict(x_test)
        for observed, estimate in zip(test.sales_per_sqm, predicted, strict=True):
            prediction_rows.append({"mês": test_month, "modelo": model_name,
                                    "observado": observed, "previsto": estimate,
                                    "erro": observed - estimate})

lag_predictions = pd.DataFrame(prediction_rows)
summary_rows = []
for model_name, group in lag_predictions.groupby("modelo"):
    summary_rows.append({"modelo": model_name,
                         "RMSE": np.sqrt(np.mean(group.erro ** 2)),
                         "MAE": np.mean(np.abs(group.erro))})
lag_summary = pd.DataFrame(summary_rows).sort_values("RMSE")
display(lag_summary.style.format({"RMSE": "{:.2f}", "MAE": "{:.2f}"}))
baseline_rmse = lag_summary.set_index("modelo").loc["loja + vendas_lag1", "RMSE"]
flow_rmse = lag_summary.set_index("modelo").loc["loja + vendas_lag1 + fluxo_lag1", "RMSE"]
print(f"Variação do RMSE ao acrescentar fluxo_lag1: {100 * (flow_rmse / baseline_rmse - 1):+.2f}%")

fold_rmse = (lag_predictions.assign(squared_error=lambda frame: frame.erro ** 2)
             .groupby(["mês", "modelo"]).squared_error.mean().pow(.5).unstack())
fold_rmse.plot(marker="o", figsize=(11, 4.5), color=["#17477d", "#0a9f9e", "#d68b28"])
plt.ylabel("RMSE"); plt.title("RMSE por mês em validação temporal expansiva")
plt.xticks(range(4, 10)); plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## Síntese

- O painel é pequeno e balanceado: dez lojas, doze meses e um único ciclo anual.
- Mês e evento estão perfeitamente confundidos; efeitos causais de eventos não são identificáveis.
- As categorias de loja são hipóteses manuais; grupos com poucas lojas não sustentam conclusões de
  segmento.
- A leitura agrupada mistura heterogeneidade estrutural entre lojas com variação mensal; a
  centralização por loja separa descritivamente esses dois níveis.
- Correlações temporais são reportadas nos deltas mensais, reduzindo o risco de relação espúria
  entre séries não estacionárias.
- O reajuste comum do aluguel vira um indicador booleano candidato, confundido com semestre.
- O valor de `flow_lag1` é julgado pelo ganho ou perda de RMSE temporal sobre a regressão com
  efeito de loja e vendas defasadas; um único ano torna esse resultado preliminar.
""",
        ),
    ],
)


notebook(
    "02_pca",
    [
        (
            "md",
            """
# 02 — Estrutura multivariada dos preditores

O PCA resume a estrutura de covariância dos preditores disponíveis antes do fechamento mensal.
As variáveis são padronizadas, o alvo `sales_per_sqm` permanece fora do ajuste e o fluxo entra com
uma defasagem mensal. A visualização concentra-se em PC1 e PC2; os demais componentes são mantidos
apenas para quantificar variância explicada e apoiar a decisão de retenção.
""",
        ),
        ("code", SETUP),
        (
            "code",
            """
import json
from pathlib import Path

from shopping_ai.analytics.pca import PCA_COLUMNS, run_pca
paths = run_pca()
config = json.loads(Path(paths["config"]).read_text(encoding="utf-8"))
variance = pd.read_csv(paths["variance"])
eigen = pd.read_csv(paths["eigenvalues"])
loadings = pd.read_csv(paths["loadings"]).set_index("variable")
communalities = pd.read_csv(paths["communalities"]).set_index("variable")
contributions = pd.read_csv(paths["contributions"]).set_index("variable")
scores = pd.read_csv(paths["scores"])
stability = pd.read_csv(paths["stability"])
input_matrix = pd.DataFrame({
    "variável": PCA_COLUMNS,
    "papel": ["contrato vigente", "histórico conhecido", "histórico conhecido",
              "calendário conhecido", "calendário conhecido", "calendário conhecido",
              "indicador contratual"],
})
display(input_matrix)
print(f"Matriz do PCA: {config['observations']} observações completas | "
      f"linhas sem histórico anterior excluídas: {config['rows_excluded_without_lag']}")
print("Transformação aplicada: StandardScaler (média 0 e desvio-padrão 1)")
""",
        ),
        (
            "md",
            """
## 1. Variância explicada e retenção

O scree plot mostra a variância concentrada em cada combinação linear. A análise paralela fornece
um critério adicional: um componente é retido quando seu autovalor supera o percentil 95 obtido em
matrizes aleatórias com a mesma dimensão.
""",
        ),
        (
            "code",
            """
retention = variance.merge(eigen[["component", "eigenvalue", "parallel_95", "retain_parallel"]],
                           on="component")
display(retention.style.format({"explained_variance_ratio": "{:.1%}",
                                "cumulative_variance_ratio": "{:.1%}",
                                "eigenvalue": "{:.3f}", "parallel_95": "{:.3f}"}))
print(f"PC1 + PC2 explicam {variance.iloc[1].cumulative_variance_ratio:.1%} da variância; "
      f"a análise paralela retém {int(eigen.retain_parallel.sum())} componentes.")
fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
axes[0].plot(eigen.component, eigen.eigenvalue, marker="o", lw=2.3, label="observado")
axes[0].plot(eigen.component, eigen.parallel_95, marker="s", ls="--", label="aleatório p95")
axes[0].axhline(1, color="gray", lw=1, ls=":", label="Kaiser = 1")
axes[0].set(title="Scree e análise paralela", ylabel="autovalor"); axes[0].legend()
axes[1].bar(variance.component, 100 * variance.explained_variance_ratio, color="#17477d")
axes[1].plot(variance.component, 100 * variance.cumulative_variance_ratio,
             color="#0a9f9e", marker="o", lw=2.2)
axes[1].set(title="Variância explicada", ylabel="percentual", ylim=(0, 105))
plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 2. Interpretação em duas dimensões

PC1 e PC2 formam o plano principal de visualização. Os loadings identificam quais variáveis
originais compõem cada direção; variáveis com vetores próximos carregam informação semelhante,
enquanto direções opostas representam co-movimento inverso. A cor das observações mostra vendas
apenas como diagnóstico posterior — o alvo não participou do ajuste.
""",
        ),
        (
            "code",
            """
score_frame = scores.merge(silver[["store_id", "store_name"]].drop_duplicates(), on="store_id")
fig, ax = plt.subplots(figsize=(11, 7))
points = ax.scatter(score_frame.PC1, score_frame.PC2, c=score_frame.sales_per_sqm,
                    cmap="viridis", s=46, alpha=.78)
arrow_scale = 2.3
for variable, row in loadings[["PC1", "PC2"]].iterrows():
    ax.arrow(0, 0, arrow_scale * row.PC1, arrow_scale * row.PC2,
             color="#c84949", width=.012, head_width=.12, length_includes_head=True)
    ax.text(arrow_scale * row.PC1 * 1.10, arrow_scale * row.PC2 * 1.10,
            variable, color="#8f2f2f", fontsize=8, ha="center")
ax.axhline(0, color="gray", lw=.8); ax.axvline(0, color="gray", lw=.8)
ax.set(xlabel=f"PC1 ({variance.iloc[0].explained_variance_ratio:.1%})",
       ylabel=f"PC2 ({variance.iloc[1].explained_variance_ratio:.1%})",
       title="Plano PC1–PC2 e loadings dos preditores")
plt.colorbar(points, ax=ax, label="Vendas/m² — diagnóstico externo")
plt.tight_layout(); plt.show()

interpretation = pd.DataFrame({
    "loading_PC1": loadings.PC1,
    "loading_PC2": loadings.PC2,
    "contribuição_PC1_pct": contributions.PC1,
    "contribuição_PC2_pct": contributions.PC2,
    "comunalidade_PC1_PC2": communalities.PC2,
}).sort_values("contribuição_PC1_pct", ascending=False)
display(interpretation.style.format(precision=3))
""",
        ),
        (
            "md",
            """
## 3. Validação técnica da solução

KMO e Bartlett descrevem a estrutura compartilhada, mas seus p-valores usuais não corrigem a
dependência dos meses dentro de cada loja. A análise paralela restringe a retenção, enquanto o
bootstrap por loja, com pareamento e alinhamento dos componentes, avalia a estabilidade dos
loadings: intervalos largos ou que cruzam zero indicam interpretações frágeis.
""",
        ),
        (
            "code",
            """
adequacy = pd.Series({"observações": config["observations"],
                      "KMO geral": config["kmo_overall"],
                      "Bartlett χ²": config["bartlett_statistic"],
                      "Bartlett p": config["bartlett_p_value"],
                      "componentes retidos (paralela)": int(eigen.retain_parallel.sum())})
display(adequacy.to_frame("valor"))

fig, axes = plt.subplots(1, 2, figsize=(14, 5))
for ax, component, color in zip(axes, ["PC1", "PC2"], ["#17477d", "#0a9f9e"], strict=True):
    stable = stability[stability.component == component].sort_values("mean")
    xerr = np.vstack([stable["mean"] - stable.ci_low, stable.ci_high - stable["mean"]])
    ax.errorbar(stable["mean"], stable.variable, xerr=xerr, fmt="o", color=color, capsize=4)
    ax.axvline(0, color="gray", ls="--")
    ax.set(xlabel="loading e IC95 bootstrap por loja", title=f"Estabilidade — {component}")
plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 4. Estrutura entre lojas × variação mensal

O PCA agrupado mistura diferenças persistentes entre lojas com mudanças mensais. Na versão
*within*, cada preditor é centralizado pela média da própria loja antes da padronização. A
comparação mostra se a dimensão principal representa posicionamento estrutural ou co-movimento no
tempo.
""",
        ),
        (
            "code",
            """
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

features = pd.read_parquet(settings.gold_dir / "model_features.parquet")
pca_frame = features.dropna(subset=list(PCA_COLUMNS)).copy()
within_frame = (pca_frame[list(PCA_COLUMNS)]
                - pca_frame.groupby("store_id")[list(PCA_COLUMNS)].transform("mean"))

def pca_summary(frame):
    z = StandardScaler().fit_transform(frame)
    fitted = PCA(n_components=len(PCA_COLUMNS)).fit(z)
    loads = fitted.components_.T * np.sqrt(fitted.explained_variance_)
    return fitted.explained_variance_ratio_, loads

pooled_var, pooled_load = pca_summary(pca_frame[list(PCA_COLUMNS)])
within_var, within_load = pca_summary(within_frame)
if np.dot(pooled_load[:, 0], within_load[:, 0]) < 0:
    within_load[:, 0] *= -1
comparison = pd.DataFrame({"variável": PCA_COLUMNS,
                           "PC1 agrupado": pooled_load[:, 0], "PC1 within": within_load[:, 0]})
display(comparison.style.format(precision=3))
print(f"Variância PC1 agrupado: {pooled_var[0]:.1%} | PC1 within: {within_var[0]:.1%}")
comparison.set_index("variável").plot.bar(figsize=(11, 4.5), color=["#17477d", "#0a9f9e"])
plt.axhline(0, color="gray", lw=.8); plt.ylabel("carga no PC1")
plt.title("A interpretação muda quando o efeito fixo da loja é removido")
plt.xticks(rotation=20, ha="right"); plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 5. PCA descritivo com vendas, como pede o RFC

O RFC-001 especifica uma matriz descritiva que inclui `sales_per_sqm` ao lado de aluguel, fluxo
contemporâneo e calendário cíclico, para analisar a covariação do alvo com os demais indicadores.
Essa matriz é exploratória por construção: nada dela entra no modelo preditivo, que usa apenas
informação defasada — a separação entre as duas matrizes está documentada no ADR-005.
""",
        ),
        (
            "code",
            """
descritivo = silver.assign(
    month_sin=np.sin(2 * np.pi * silver.month_number / 12),
    month_cos=np.cos(2 * np.pi * silver.month_number / 12),
)
DESCRIPTIVE_COLUMNS = ["sales_per_sqm", "rent_per_sqm", "visitor_flow_thousands",
                       "month_sin", "month_cos"]
z_descritivo = StandardScaler().fit_transform(descritivo[DESCRIPTIVE_COLUMNS])
pca_descritivo = PCA(n_components=len(DESCRIPTIVE_COLUMNS)).fit(z_descritivo)
descriptive_var = pca_descritivo.explained_variance_ratio_
descriptive_load = pca_descritivo.components_.T * np.sqrt(pca_descritivo.explained_variance_)
descriptive_frame = pd.DataFrame(descriptive_load[:, :2],
                                 index=DESCRIPTIVE_COLUMNS, columns=["PC1", "PC2"])
display(descriptive_frame.reindex(
    descriptive_frame.PC1.abs().sort_values(ascending=False).index).style.format(precision=3))
print(f"Variância explicada — PC1: {descriptive_var[0]:.1%} | PC2: {descriptive_var[1]:.1%}")
nivel = descriptive_frame.loc[["sales_per_sqm", "rent_per_sqm",
                               "visitor_flow_thousands"], "PC1"]
print("Vendas, aluguel e fluxo com o mesmo sinal no PC1:",
      bool((np.sign(nivel) == np.sign(nivel.iloc[0])).all()))
""",
        ),
        (
            "md",
            """
## Síntese

- Duas matrizes com papéis distintos: a preditiva usa apenas preditores disponíveis antes do
  fechamento mensal; a descritiva do RFC inclui `sales_per_sqm` para leitura de covariação e
  não alimenta modelo algum.
- PC1 e PC2 concentram 65,1% da variância, e a análise paralela retém esses dois componentes.
- O KMO geral de 0,553 indica adequação apenas moderada; a redução é útil como síntese exploratória,
  mas não substitui as variáveis originais sem validação preditiva.
- Os loadings identificam quais preditores formam cada efeito combinado, e o bootstrap explicita a
  estabilidade dessas interpretações.
- A comparação agrupado/*within* distingue heterogeneidade estrutural de co-movimento mensal.
- Loadings descrevem estrutura não supervisionada. Relevância para previsão é estabelecida por
  RMSE temporal, ablação e importância supervisionada no notebook de seleção de modelos.
""",
        ),
    ],
)


notebook(
    "03_model_selection",
    [
        (
            "md",
            """
# 03 — Forecast mensal e seleção de modelos

O instante de previsão é o início do mês. Aluguel, categoria e calendário do período são conhecidos;
vendas e fluxo correntes não são. O problema é formulado como regressão supervisionada com
variáveis defasadas. A seleção usa validação temporal expansiva e RMSE, enquanto um teste separado
mede o desempenho para lojas sem histórico no treino.
""",
        ),
        ("code", SETUP),
        (
            "code",
            """
import json
from pathlib import Path

from IPython.utils.io import capture_output
from shopping_ai.modeling.training import train_models
with capture_output():
    result = train_models()
leaderboard = pd.read_csv(result["leaderboard"])
predictions = pd.read_parquet(result["predictions"])
importance = pd.read_csv(result["importance"])
shap = pd.read_csv(result["shap"])
metadata = json.loads(Path(result["metadata"]).read_text(encoding="utf-8"))
print(f"Campeão publicado: {result['champion']}")
display(leaderboard.style.format(precision=3))
""",
        ),
        (
            "md",
            """
## 1. Erro de forecast em origem expansiva

Para prever cada mês de abril a setembro, o treino contém somente meses anteriores. O RMSE pooled
penaliza mais os erros grandes e orienta a seleção; o MAE permanece como medida complementar.
Outubro a dezembro não participa da escolha do modelo. Entre modelos com RMSE até 1% do melhor,
prevalece o candidato mais simples.
""",
        ),
        (
            "code",
            """
ordered = leaderboard.sort_values("rmse", ascending=True)
fig, ax = plt.subplots(figsize=(10, 4.8))
error = np.vstack([ordered.rmse - ordered.rmse_ci_low,
                   ordered.rmse_ci_high - ordered.rmse])
ax.barh(ordered.model, ordered.rmse,
        color=["#0a9f9e" if model == result["champion"] else "#17477d"
               for model in ordered.model])
ax.errorbar(ordered.rmse, ordered.model, xerr=error, fmt="none",
            ecolor="#17233f", capsize=4)
ax.set(xlabel="RMSE temporal", title="Rolling origin: RMSE pooled e IC95 exploratório")
plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 2. Loja conhecida, loja inédita com histórico e cold start

O teste principal prevê meses futuros das lojas observadas. Na transferência com histórico, a
identidade da loja é removida do treino, mas seus lags operacionais continuam disponíveis. No
*cold start* real, esses lags também são mascarados: restam apenas atributos conhecidos de uma
loja nova, como aluguel e categoria. As duas perguntas são reportadas separadamente.
""",
        ),
        (
            "code",
            """
strategy = leaderboard.set_index("model")[
    ["rmse", "unseen_history_rmse", "cold_start_rmse"]
].rename(columns={
    "rmse": "rolling origin",
    "unseen_history_rmse": "loja inédita com histórico",
    "cold_start_rmse": "cold start sem histórico",
})
display(strategy.style.format(precision=2))
strategy.plot.bar(figsize=(11, 4.5), color=["#17477d", "#0a9f9e", "#d68b28"])
plt.ylabel("RMSE"); plt.title("Três condições de generalização")
plt.xticks(rotation=0); plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 3. Previsões fora do fold e resíduos do campeão

Cada ponto abaixo foi previsto por um ajuste que não viu aquele mês. A linha diagonal representa
calibração perfeita; o gráfico de resíduos procura funil, curvatura e viés.
""",
        ),
        (
            "code",
            """
champion_predictions = predictions[predictions.model == result["champion"]].copy()
fig, axes = plt.subplots(1, 2, figsize=(13, 5))
axes[0].scatter(champion_predictions.sales_per_sqm, champion_predictions.prediction,
                color="#17477d", alpha=.72)
low = min(champion_predictions.sales_per_sqm.min(), champion_predictions.prediction.min())
high = max(champion_predictions.sales_per_sqm.max(), champion_predictions.prediction.max())
axes[0].plot([low, high], [low, high], color="#c84949", ls="--")
axes[0].set(xlabel="observado", ylabel="previsto", title="Calibração fora do fold")
axes[1].scatter(champion_predictions.prediction, champion_predictions.residual,
                color="#0a9f9e", alpha=.72)
axes[1].axhline(0, color="gray", ls="--")
axes[1].set(xlabel="previsto", ylabel="resíduo (observado − previsto)", title="Resíduos × previsto")
plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 4. Ablação de features e codificação do calendário

A ablação acrescenta blocos de informação à mesma regressão Ridge. A diferença de RMSE mostra o
valor incremental de vendas anteriores, histórico de fluxo e identidade da loja. Em paralelo,
comparamos calendário cíclico e one-hot sob os mesmos cortes temporais; a escolha não é feita por
preferência visual, mas por generalização fora do treino.
""",
        ),
        (
            "code",
            """
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

features = pd.read_parquet(settings.gold_dir / "model_features.parquet")

def ridge_pipeline(numeric_columns, categorical_columns):
    numeric = Pipeline([("impute", SimpleImputer(strategy="median")),
                        ("scale", StandardScaler())])
    categorical = Pipeline([("impute", SimpleImputer(strategy="most_frequent")),
                            ("encode", OneHotEncoder(handle_unknown="ignore",
                                                     sparse_output=False))])
    return Pipeline([
        ("preprocess", ColumnTransformer([("numeric", numeric, numeric_columns),
                                           ("categorical", categorical,
                                            categorical_columns)])),
        ("model", Ridge(alpha=10.0)),
    ])

def evaluate_feature_set(numeric_columns, categorical_columns):
    rolling_errors = []
    for month in range(4, 10):
        train = features[features.month_number < month]
        test = features[features.month_number == month]
        model = ridge_pipeline(numeric_columns, categorical_columns)
        columns = numeric_columns + categorical_columns
        model.fit(train[columns], train.sales_per_sqm)
        rolling_errors.extend(test.sales_per_sqm - model.predict(test[columns]))

    unseen_errors = []
    cold_errors = []
    history_columns = [
        column for column in ["sales_lag1", "visitor_flow_lag1",
                              "visitor_flow_rolling_3", "visitor_flow_growth_lag1"]
        if column in numeric_columns
    ]
    for store_id in sorted(features.store_id.unique()):
        train = features[(features.store_id != store_id) & (features.month_number <= 9)]
        test = features[(features.store_id == store_id) & (features.month_number >= 10)].copy()
        model = ridge_pipeline(numeric_columns, categorical_columns)
        columns = numeric_columns + categorical_columns
        model.fit(train[columns], train.sales_per_sqm)
        unseen_errors.extend(test.sales_per_sqm - model.predict(test[columns]))
        cold_test = test.copy()
        cold_test.loc[:, history_columns] = np.nan
        cold_errors.extend(test.sales_per_sqm - model.predict(cold_test[columns]))
    return (
        np.sqrt(np.mean(np.square(rolling_errors))),
        np.sqrt(np.mean(np.square(unseen_errors))),
        np.sqrt(np.mean(np.square(cold_errors))),
    )

calendar = ["month_sin", "month_cos", "promotional_period", "rent_increased"]
sales_history = ["sales_lag1"]
flow_last = ["visitor_flow_lag1"]
flow_history = ["visitor_flow_rolling_3", "visitor_flow_growth_lag1"]
ablation_specs = {
    "aluguel + calendário + categoria": (["rent_per_sqm", *calendar], ["store_category"]),
    "+ vendas_lag1": (["rent_per_sqm", *calendar, *sales_history], ["store_category"]),
    "+ fluxo_lag1": (["rent_per_sqm", *calendar, *sales_history, *flow_last],
                      ["store_category"]),
    "+ histórico de fluxo": (["rent_per_sqm", *calendar, *sales_history, *flow_last,
                               *flow_history], ["store_category"]),
    "+ identidade da loja": (["rent_per_sqm", *calendar, *sales_history, *flow_last,
                               *flow_history], ["store_category", "store_id"]),
}
ablation_rows = []
for name, (numeric_columns, categorical_columns) in ablation_specs.items():
    rolling_rmse, unseen_rmse, cold_rmse = evaluate_feature_set(
        numeric_columns, categorical_columns)
    ablation_rows.append({"especificação": name, "RMSE rolling": rolling_rmse,
                          "RMSE inédita com histórico": unseen_rmse,
                          "RMSE cold start": cold_rmse})
ablation = pd.DataFrame(ablation_rows)
display(ablation.style.format({"RMSE rolling": "{:.2f}", "RMSE cold start": "{:.2f}"}))
sales_baseline = ablation.loc[1, "RMSE rolling"]
flow_complete = ablation.loc[3, "RMSE rolling"]
print(f"Ganho do bloco completo de fluxo sobre a base com vendas_lag1: "
      f"{100 * (1 - flow_complete / sales_baseline):+.2f}% no RMSE rolling.")

history = ["rent_per_sqm", *sales_history, *flow_last, *flow_history]
calendar_specs = {
    "sem calendário": (history, ["store_category"]),
    "seno/cosseno": ([*history, *calendar], ["store_category"]),
    "mês one-hot": (history, ["store_category", "month_number"]),
}
calendar_rows = []
for name, (numeric_columns, categorical_columns) in calendar_specs.items():
    rolling_rmse, unseen_rmse, cold_rmse = evaluate_feature_set(
        numeric_columns, categorical_columns)
    calendar_rows.append({"codificação": name, "RMSE rolling": rolling_rmse,
                          "RMSE inédita com histórico": unseen_rmse,
                          "RMSE cold start": cold_rmse})
calendar_comparison = pd.DataFrame(calendar_rows)
display(calendar_comparison.style.format({"RMSE rolling": "{:.2f}",
                                          "RMSE cold start": "{:.2f}"}))
best_calendar = calendar_comparison.loc[calendar_comparison["RMSE rolling"].idxmin(),
                                        "codificação"]
print(f"Melhor especificação de calendário no rolling origin: {best_calendar}.")

fig, axes = plt.subplots(1, 2, figsize=(15, 5))
axes[0].barh(ablation["especificação"], ablation["RMSE rolling"], color="#17477d")
axes[0].set(title="Ablação — rolling origin", xlabel="RMSE")
axes[1].bar(calendar_comparison["codificação"], calendar_comparison["RMSE rolling"],
            color="#0a9f9e")
axes[1].set(title="Codificação do calendário", ylabel="RMSE")
axes[1].tick_params(axis="x", rotation=20)
plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 5. Onde o modelo erra?

MAE por mês procura sazonalidade não aprendida; MAE por loja procura segmentos sistematicamente
mais difíceis. Isso é mais acionável do que uma única média global.
""",
        ),
        (
            "code",
            """
error_frame = champion_predictions.merge(
    silver[["store_id", "store_name", "month_number", "month_name"]],
    on=["store_id", "month_number"], how="left")
error_frame["abs_error"] = error_frame.residual.abs()
by_month = error_frame.groupby(["month_number", "month_name"]).abs_error.mean().reset_index()
by_store = error_frame.groupby("store_name").abs_error.mean().sort_values()
fig, axes = plt.subplots(1, 2, figsize=(14, 4.8))
axes[0].bar(by_month.month_name, by_month.abs_error, color="#17477d")
axes[0].tick_params(axis="x", rotation=40); axes[0].set(title="MAE por mês", ylabel="erro absoluto")
axes[1].barh(by_store.index, by_store.values, color="#0a9f9e")
axes[1].set(title="MAE por loja", xlabel="erro absoluto")
plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 6. Importância supervisionada e SHAP

Permutação mede quanto o RMSE do campeão piora ao embaralhar uma variável. SHAP é calculado no
CatBoost e descreve a magnitude média das contribuições desse candidato. São explicações de modelos
diferentes e não devem ser confundidas com efeito causal.
""",
        ),
        (
            "code",
            """
fig, axes = plt.subplots(1, 2, figsize=(14, 5))
perm = importance.sort_values("importance_mean")
axes[0].barh(perm.feature, perm.importance_mean, xerr=perm.importance_std, color="#17477d")
axes[0].set(title=f"Importância por permutação — {result['champion']}", xlabel="aumento do RMSE")
shap_plot = shap.sort_values("mean_absolute_shap")
axes[1].barh(shap_plot.feature, shap_plot.mean_absolute_shap, color="#0a9f9e")
axes[1].set(title="SHAP médio absoluto — CatBoost", xlabel="|SHAP| médio")
plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 7. Teste temporal e limites publicados

Treinar em janeiro–setembro e testar outubro–dezembro é um teste de extrapolação particularmente
duro, pois segura justamente o trimestre de maior nível. Ainda assim, um único ano não fornece um
segundo ciclo sazonal para validação de longo prazo.
""",
        ),
        (
            "code",
            """
display(pd.Series(metadata["final_holdout"], name="holdout temporal final"))
print("Intervalo empírico de resíduos 95%:", metadata["residual_interval_95"])
print("\\nLimitações publicadas:")
for limitation in metadata["limitations"]:
    print("•", limitation)
""",
        ),
        (
            "md",
            """
## 8. Leave-One-Month-Out — a validação complementar do RFC

O RFC-001 define Leave-One-Month-Out como validação principal. A seleção operacional usa rolling
origin, e o ADR-005 documenta a divergência: no LOMO o treino contém meses posteriores ao mês de
teste, então lags calculados sobre o próprio futuro são conhecidos e o resultado mede a
interpolação de um mês ausente, não forecast. Os recortes tampouco cobrem os mesmos meses: o LOMO
percorre os 12, incluindo janeiro sem lags e os extremos de novembro e dezembro, enquanto a
seleção rolling origin corre de abril a setembro — por isso os números não são diretamente
comparáveis e o LOMO fica publicado como leitura complementar.
""",
        ),
        (
            "code",
            """
from shopping_ai.modeling.registry import FEATURES, create_predictor

lomo_errors = []
for month in range(1, 13):
    train = features[features.month_number != month]
    test = features[features.month_number == month]
    lomo_model = create_predictor(str(metadata["model_name"]))
    lomo_model.fit(train[list(FEATURES)], train.sales_per_sqm)
    lomo_errors.extend(test.sales_per_sqm - lomo_model.predict(test[list(FEATURES)]))
lomo = pd.Series(lomo_errors, name="erro LOMO")
champion_mae = float(leaderboard.set_index("model").loc[str(metadata["model_name"]), "mae"])
display(pd.Series({
    "MAE Leave-One-Month-Out (12 folds)": lomo.abs().mean(),
    "RMSE Leave-One-Month-Out (12 folds)": float(np.sqrt((lomo ** 2).mean())),
    "MAE rolling origin (seleção)": champion_mae,
    "MAE holdout final (out–dez)": float(metadata["final_holdout"]["mae"]),
}, name="comparação de recortes").to_frame())
""",
        ),
        (
            "md",
            """
## Síntese

- O forecast usa somente informações disponíveis antes do fechamento do mês; fluxo corrente e
  vendas correntes não entram como preditores.
- A escolha do campeão considera RMSE em origem expansiva e preferência explícita por simplicidade.
- Rolling origin, transferência com histórico e cold start real respondem perguntas diferentes;
  o Leave-One-Month-Out do RFC fica publicado como leitura complementar de interpolação.
- `sales_lag1` concentra o maior ganho incremental. O bloco de histórico de fluxo piora o rolling
  origin (−19,3% de RMSE) e só ajuda na transferência para loja inédita e no cold start;
  `flow_lag1`, adicionado à base com `sales_lag1`, não melhora a regressão.
- A identidade da loja não supera a categoria e piora o cold start. Mês one-hot vence o rolling
  origin, mas nenhuma codificação mensal supera a especificação sem calendário na transferência e
  no cold start; seno/cosseno perde nas três leituras.
- Importância por permutação e SHAP explicam comportamento preditivo, não causalidade.
- Com um único ciclo anual e dez lojas, sazonalidade futura e novas categorias continuam sendo
  extrapolações com evidência limitada.
""",
        ),
    ],
)

generated = (
    f"{ONLY_NOTEBOOK}.ipynb"
    if ONLY_NOTEBOOK
    else "01_eda.ipynb, 02_pca.ipynb, 03_model_selection.ipynb"
)
print("Notebooks gerados:", generated)
