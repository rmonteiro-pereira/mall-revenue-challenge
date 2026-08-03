"""Generate the three reviewable analytical notebooks.

The notebooks are generated from Python so their sources remain reviewable. Run this
file and then execute the notebooks in order before publishing them with outputs.
"""

from __future__ import annotations

from pathlib import Path

import nbformat as nbf

ROOT = Path(__file__).resolve().parent


def notebook(name: str, cells: list[tuple[str, str]]) -> None:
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
from pathlib import Path
import json
import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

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
features = pd.read_parquet(settings.gold_dir / "model_features.parquet")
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
**entre lojas** de variação **dentro da mesma loja**, mede o paradoxo de Simpson observado no
fluxo, verifica o confundimento entre mês e evento e testa as principais hipóteses dos resíduos.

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
## 3. Sazonalidade e confundimento mês–evento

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
## 4. Entre lojas × dentro da loja: o paradoxo de Simpson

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
fig.suptitle("Paradoxo de Simpson: a agregação esconde a relação fluxo–vendas", fontweight="bold")
plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 5. Decomposição da variância e o degrau do aluguel

O aluguel funciona principalmente como atributo entre lojas. A razão abaixo compara o desvio das
médias das lojas com o desvio mensal médio dentro delas. Também verificamos se há mudança comum
entre os dois semestres, que pode ser contratual e não sazonal.
""",
        ),
        (
            "code",
            """
spread = []
for column in numeric:
    between = silver.groupby("store_id")[column].mean().std(ddof=1)
    within_sd = silver.groupby("store_id")[column].std(ddof=1).mean()
    spread.append({"variável": labels[column], "desvio entre lojas": between,
                   "desvio dentro da loja": within_sd, "razão entre/dentro": between / within_sd})
display(pd.DataFrame(spread).style.format(precision=3))

h1 = monthly.loc[monthly.month_number <= 6, "aluguel"].mean()
h2 = monthly.loc[monthly.month_number >= 7, "aluguel"].mean()
print(f"Mudança média do aluguel H1 → H2: {100 * (h2 / h1 - 1):+.2f}%")
fig, ax = plt.subplots(figsize=(11, 4))
ax.step(monthly.month_name, monthly.aluguel, where="mid", color="#77539a", lw=2.5)
ax.axvline(5.5, color="#c84949", ls="--", label="início do segundo semestre")
ax.set_ylabel("Aluguel/m² médio"); ax.tick_params(axis="x", rotation=35)
ax.set_title("Aluguel/m²: mudança de nível comum às lojas")
ax.legend(); plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 6. Co-movimento do fluxo entre lojas

Se as séries de fluxo sobem e descem juntas, o sinal é mais compatível com tráfego do shopping do
que com choques independentes em cada loja.
""",
        ),
        (
            "code",
            """
pivot_flow = silver.pivot(
    index="month_number", columns="store_name", values="visitor_flow_thousands"
)
flow_corr = pivot_flow.corr()
upper = flow_corr.where(np.triu(np.ones(flow_corr.shape), 1).astype(bool)).stack()
print(
    f"Correlação entre lojas — mínimo: {upper.min():.3f}, "
    f"mediana: {upper.median():.3f}, máximo: {upper.max():.3f}"
)
fig, ax = plt.subplots(figsize=(8, 6.5))
image = ax.imshow(flow_corr, cmap="YlGnBu", vmin=flow_corr.min().min(), vmax=1)
ax.set_xticks(range(len(flow_corr)), flow_corr.columns, rotation=55, ha="right", fontsize=8)
ax.set_yticks(range(len(flow_corr)), flow_corr.index, fontsize=8)
ax.set_title("Correlação do fluxo mensal entre lojas")
plt.colorbar(image, ax=ax, fraction=.046); plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 7. Diagnósticos do modelo associativo

Para testar hipóteses estatísticas, ajustamos `log(vendas) ~ log(fluxo) + efeito fixo de loja`.
Breusch–Pagan e White testam heterocedasticidade; Durbin–Watson observa dependência serial;
Jarque–Bera e Shapiro avaliam normalidade; RESET procura forma funcional omitida. Com somente dez
lojas, p-valores assintóticos devem ser tratados como sinais, não como prova definitiva.
""",
        ),
        (
            "code",
            """
import statsmodels.formula.api as smf
from statsmodels.stats.diagnostic import het_breuschpagan, het_white, linear_reset
from statsmodels.stats.stattools import durbin_watson, jarque_bera
from statsmodels.stats.outliers_influence import OLSInfluence, variance_inflation_factor

diagnostic = silver.assign(log_sales=np.log(silver.sales_per_sqm),
                           log_flow=np.log(silver.visitor_flow_thousands))
fit = smf.ols("log_sales ~ log_flow + C(store_id)", data=diagnostic).fit()
bp = het_breuschpagan(fit.resid, fit.model.exog)
white = het_white(fit.resid, fit.model.exog)
jb = jarque_bera(fit.resid)
shapiro = stats.shapiro(fit.resid)
reset = linear_reset(fit, power=2, use_f=True)
tests = pd.DataFrame([
    ["Breusch–Pagan", bp[0], bp[1], "H0: variância constante"],
    ["White", white[0], white[1], "H0: variância constante"],
    ["Jarque–Bera", jb[0], jb[1], "H0: resíduos normais"],
    ["Shapiro–Wilk", shapiro.statistic, shapiro.pvalue, "H0: resíduos normais"],
    ["Ramsey RESET", float(reset.fvalue), float(reset.pvalue), "H0: forma funcional adequada"],
], columns=["teste", "estatística", "p_valor", "hipótese_nula"])
display(tests.style.format({"estatística": "{:.4f}", "p_valor": "{:.6f}"}))
print(f"Durbin–Watson (ordenação loja/mês): {durbin_watson(fit.resid):.3f}")
print(f"Elasticidade associativa estimada do fluxo: {fit.params['log_flow']:.3f}")

fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
axes[0].scatter(fit.fittedvalues, fit.resid, color="#0a9f9e", alpha=.75)
axes[0].axhline(0, color="gray", ls="--"); axes[0].set(xlabel="ajustado", ylabel="resíduo",
                                                         title="Resíduos × valores ajustados")
stats.probplot(fit.resid, dist="norm", plot=axes[1]); axes[1].set_title("Q–Q dos resíduos")
plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 8. Influência

Cook combina tamanho do resíduo e alavancagem. O corte `4/n` é uma regra de triagem; observações
marcadas precisam ser examinadas e não simplesmente apagadas.
""",
        ),
        (
            "code",
            """
influence = OLSInfluence(fit)
cook = influence.cooks_distance[0]
cutoff = 4 / len(diagnostic)
marked = diagnostic.loc[cook > cutoff, ["store_name", "month_name", "sales_per_sqm"]].copy()
marked["cook"] = cook[cook > cutoff]
print(f"Corte 4/n = {cutoff:.4f} | observações acima do corte: {len(marked)}")
display(marked.sort_values("cook", ascending=False))
fig, ax = plt.subplots(figsize=(12, 3.8))
ax.stem(np.arange(len(cook)), cook, linefmt="#17477d", markerfmt=" ", basefmt=" ")
ax.axhline(cutoff, color="#c84949", ls="--", label="4/n")
ax.set(xlabel="observação", ylabel="distância de Cook", title="Influência no modelo associativo")
ax.legend(); plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## Síntese

- O painel é pequeno e balanceado: dez lojas, doze meses e um único ciclo anual.
- Mês e evento estão perfeitamente confundidos; efeitos causais de eventos não são identificáveis.
- A leitura pooled subestima a relação mensal entre fluxo e vendas: o controle por loja revela o
  paradoxo de Simpson.
- O aluguel separa principalmente lojas e apresenta mudança de nível; não deve ser interpretado
  automaticamente como alavanca mensal.
- Os testes de resíduos informam as limitações do modelo associativo e devem acompanhar qualquer
  intervalo ou cenário publicado.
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
# 02 — PCA, adequação e estabilidade

O PCA descreve covariação; ele não mede importância supervisionada nem causalidade. Este notebook
publica os artefatos, testa adequação com KMO/Bartlett, compara autovalores com análise paralela,
inspeciona cargas e estabilidade por bootstrap e recupera a distinção crítica entre PCA agrupado
e PCA *within*.
""",
        ),
        ("code", SETUP),
        (
            "code",
            """
from shopping_ai.analytics.pca import run_pca
paths = run_pca()
config = json.loads(Path(paths["config"]).read_text(encoding="utf-8"))
variance = pd.read_csv(paths["variance"])
eigen = pd.read_csv(paths["eigenvalues"])
loadings = pd.read_csv(paths["loadings"]).set_index("variable")
communalities = pd.read_csv(paths["communalities"]).set_index("variable")
contributions = pd.read_csv(paths["contributions"]).set_index("variable")
scores = pd.read_csv(paths["scores"])
stability = pd.read_csv(paths["stability"])
pd.Series({"observações": config["observations"], "KMO geral": config["kmo_overall"],
           "Bartlett χ²": config["bartlett_statistic"], "Bartlett p": config["bartlett_p_value"]})
""",
        ),
        (
            "md",
            """
## 1. Quantos componentes reter?

O critério visual, a variância acumulada e a análise paralela são mostrados juntos. Na análise
paralela, um componente só é retido quando seu autovalor supera o percentil 95 de dados aleatórios
com a mesma dimensão.
""",
        ),
        (
            "code",
            """
display(variance)
display(eigen)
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
## 2. Cargas, contribuições e comunalidades

Carga é a correlação aproximada entre variável e componente. Contribuição divide a formação de
cada eixo; comunalidade informa quanto da variância da variável foi recuperado até cada componente.
""",
        ),
        (
            "code",
            """
fig, axes = plt.subplots(1, 2, figsize=(14, 5))
for ax, table, title, cmap in [(axes[0], loadings, "Cargas", "RdBu_r"),
                               (axes[1], contributions, "Contribuição (%)", "YlGnBu")]:
    image = ax.imshow(table, cmap=cmap, aspect="auto")
    ax.set_xticks(range(table.shape[1]), table.columns)
    ax.set_yticks(range(table.shape[0]), table.index)
    for i in range(table.shape[0]):
        for j in range(table.shape[1]):
            ax.text(j, i, f"{table.iloc[i, j]:.2f}", ha="center", va="center", fontsize=8)
    ax.set_title(title); plt.colorbar(image, ax=ax, fraction=.045)
plt.tight_layout(); plt.show()
display(communalities.style.format(precision=3))
""",
        ),
        (
            "md",
            """
## 3. Mapa das observações

Os escores PC1–PC2 mostram se o PCA está separando lojas, meses ou ambos. Separação persistente por
loja indica que o eixo resume heterogeneidade estrutural, não necessariamente uma alavanca mensal.
""",
        ),
        (
            "code",
            """
score_frame = scores.merge(silver[["store_id", "store_name"]].drop_duplicates(), on="store_id")
fig, ax = plt.subplots(figsize=(10, 6))
for store, group in score_frame.groupby("store_name"):
    ax.scatter(group.PC1, group.PC2, s=35, alpha=.75, label=store)
ax.axhline(0, color="gray", lw=.8); ax.axvline(0, color="gray", lw=.8)
ax.set(xlabel="PC1", ylabel="PC2", title="Escores das observações por loja")
ax.legend(fontsize=7, ncol=2, bbox_to_anchor=(1.02, 1), loc="upper left")
plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 4. Estabilidade das cargas

O bootstrap reamostra as 120 observações e realinha o sinal dos componentes. Intervalos largos ou
que cruzam zero indicam uma interpretação instável da carga.
""",
        ),
        (
            "code",
            """
pc1 = stability[stability.component == "PC1"].sort_values("mean")
fig, ax = plt.subplots(figsize=(10, 4.5))
xerr = np.vstack([pc1["mean"] - pc1.ci_low, pc1.ci_high - pc1["mean"]])
ax.errorbar(pc1["mean"], pc1.variable, xerr=xerr, fmt="o", color="#17477d", capsize=4)
ax.axvline(0, color="gray", ls="--")
ax.set(
    xlabel="carga PC1 e IC95 bootstrap",
    title="Estabilidade das cargas do primeiro componente",
)
plt.tight_layout(); plt.show()
display(pc1[["variable", "mean", "std", "ci_low", "ci_high"]].style.format(precision=3))
""",
        ),
        (
            "md",
            """
## 5. PCA agrupado × PCA within

Este é o diagnóstico que impede uma leitura enganosa. O PCA agrupado mistura diferenças entre
lojas e mudanças mensais. No PCA *within*, cada variável é centralizada pela média da loja antes da
padronização; assim o eixo descreve co-movimento mensal com o nível da loja controlado.
""",
        ),
        (
            "code",
            """
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

base_columns = ["sales_per_sqm", "rent_per_sqm", "visitor_flow_thousands"]
within_frame = silver[base_columns] - silver.groupby("store_id")[base_columns].transform("mean")

def pca_summary(frame):
    z = StandardScaler().fit_transform(frame)
    fitted = PCA(n_components=len(base_columns)).fit(z)
    loads = fitted.components_.T * np.sqrt(fitted.explained_variance_)
    if loads[0, 0] < 0:
        loads[:, 0] *= -1
    return fitted.explained_variance_ratio_, loads

pooled_var, pooled_load = pca_summary(silver[base_columns])
within_var, within_load = pca_summary(within_frame)
comparison = pd.DataFrame({"variável": base_columns,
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
## Síntese

- KMO e Bartlett respondem se existe estrutura compartilhada; não transformam PCA em importância.
- Scree, análise paralela e bootstrap evitam escolher e nomear componentes apenas por aparência.
- O mapa de escores revela quanto os componentes separam lojas.
- A comparação agrupado/*within* mostra que aluguel pode carregar por distinguir lojas, enquanto
  fluxo e vendas dominam a variação mensal controlada por loja.
- Para prever vendas, a evidência supervisionada do notebook 03 tem precedência sobre as cargas.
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
# 03 — Seleção, validação e diagnóstico dos modelos

Todos os candidatos usam os mesmos folds. A seleção principal deixa um mês inteiro de fora
(*leave-one-month-out*); deixar uma loja de fora é um teste de estresse para generalização entre
lojas. O notebook compara erro, incerteza, resíduos, estabilidade por mês/loja e explicações.
""",
        ),
        ("code", SETUP),
        (
            "code",
            """
from shopping_ai.modeling.training import train_models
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
## 1. Erro principal e incerteza entre folds

O MAE é comparado com intervalo bootstrap dos doze folds mensais. O modelo simples permanece
preferível quando seu erro está até 1% do melhor, evitando complexidade sem ganho material.
""",
        ),
        (
            "code",
            """
ordered = leaderboard.sort_values("mae", ascending=True)
fig, ax = plt.subplots(figsize=(10, 4.8))
error = np.vstack([ordered.mae - ordered.mae_ci_low, ordered.mae_ci_high - ordered.mae])
ax.barh(ordered.model, ordered.mae, color=["#0a9f9e" if model == result["champion"] else "#17477d"
                                          for model in ordered.model])
ax.errorbar(ordered.mae, ordered.model, xerr=error, fmt="none", ecolor="#17233f", capsize=4)
ax.set(xlabel="MAE de validação", title="Leave-one-month-out: erro médio e IC95 entre folds")
plt.tight_layout(); plt.show()
""",
        ),
        (
            "md",
            """
## 2. Robustez entre estratégias

Um bom resultado ao deixar meses de fora não garante generalização para uma loja inédita. A
distância entre MAE mensal e MAE LOSO torna essa diferença explícita.
""",
        ),
        (
            "code",
            """
strategy = leaderboard.set_index("model")[["mae", "loso_mae"]].rename(
    columns={"mae": "mês deixado de fora", "loso_mae": "loja deixada de fora"})
display(strategy.style.format(precision=2))
strategy.plot.bar(figsize=(11, 4.5), color=["#17477d", "#0a9f9e"])
plt.ylabel("MAE"); plt.title("Generalização temporal relativa × generalização entre lojas")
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
## 4. Heterocedasticidade e normalidade dos erros de validação

Os testes são aplicados aos resíduos fora do fold. Breusch–Pagan e White verificam se a variância
do erro muda com o nível previsto; Jarque–Bera e Shapiro verificam normalidade. Intervalos empíricos
de resíduos são mais defensáveis quando essas hipóteses falham.
""",
        ),
        (
            "code",
            """
import statsmodels.api as sm
from statsmodels.stats.diagnostic import het_breuschpagan, het_white
from statsmodels.stats.stattools import jarque_bera

exog = sm.add_constant(champion_predictions[["prediction"]])
bp = het_breuschpagan(champion_predictions.residual, exog)
white = het_white(champion_predictions.residual, exog)
jb = jarque_bera(champion_predictions.residual)
sw = stats.shapiro(champion_predictions.residual)
diagnostics = pd.DataFrame([
    ["Breusch–Pagan", bp[0], bp[1], "variância constante"],
    ["White", white[0], white[1], "variância constante"],
    ["Jarque–Bera", jb[0], jb[1], "normalidade"],
    ["Shapiro–Wilk", sw.statistic, sw.pvalue, "normalidade"],
], columns=["teste", "estatística", "p_valor", "H0"])
display(diagnostics.style.format({"estatística": "{:.4f}", "p_valor": "{:.6f}"}))
fig, ax = plt.subplots(figsize=(6.5, 5))
stats.probplot(champion_predictions.residual, dist="norm", plot=ax)
ax.set_title("Q–Q dos resíduos fora do fold"); plt.tight_layout(); plt.show()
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

Permutação mede quanto o erro do campeão piora ao embaralhar uma variável. SHAP é calculado no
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
axes[0].set(title=f"Importância por permutação — {result['champion']}", xlabel="aumento do MAE")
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
display(pd.Series(metadata["temporal_stress_test"], name="teste temporal"))
print("Intervalo empírico de resíduos 95%:", metadata["residual_interval_95"])
print("\\nLimitações publicadas:")
for limitation in metadata["limitations"]:
    print("•", limitation)
""",
        ),
        (
            "md",
            """
## Síntese

- A escolha do campeão considera erro fora do fold e preferência explícita por simplicidade.
- LOMO e LOSO respondem perguntas diferentes; ambas permanecem visíveis.
- Resíduos, heterocedasticidade, normalidade e cortes por mês/loja acompanham a métrica global.
- Importância por permutação e SHAP explicam comportamento preditivo, não causalidade.
- A previsão futura é posterior ao histórico disponível, mas sua incerteza continua limitada por
  haver somente um ciclo anual.
""",
        ),
    ],
)

print("Notebooks gerados:", "01_eda.ipynb, 02_pca.ipynb, 03_model_selection.ipynb")
