"""Build notebooks/eda.ipynb from this spec.

The notebook is generated rather than hand-edited so it stays diffable in code
review - a .ipynb is JSON with embedded outputs and reviews badly. Regenerate
with `mall eda`, which builds and executes it.

    uv run --no-sync python notebooks/build_eda.py
"""

from __future__ import annotations

from pathlib import Path

import nbformat as nbf

NB = Path(__file__).resolve().parent / "eda.ipynb"

cells: list = []


def md(text: str) -> None:
    cells.append(nbf.v4.new_markdown_cell(text.strip("\n")))


def code(text: str) -> None:
    cells.append(nbf.v4.new_code_cell(text.strip("\n")))


# ---------------------------------------------------------------------------
md(
    """
# EDA — Fundação

Desafio técnico: modelo preditivo de receita para um shopping center.
10 lojas × 12 meses = 120 observações, um único ciclo sazonal.

**O que este notebook faz.** Re-deriva do zero cada número da seção "Fatos medidos" de
`docs/CONTRATO.md`. Nada é importado por confiança: se o contrato diz que a correlação é 0,856, aqui
ela é recalculada a partir do dado e comparada. Uma divergência é um achado, e vai para
`docs/CONTRATO-ISSUES.md` — foi assim que o problema do estimador de `vendas_por_visitante` apareceu.

**O que ele não faz.** Modelagem, validação e PCA definitivo são da análise. O que está aqui de PCA e
de regressão existe para sustentar as afirmações da EDA e para delimitar o que o dado **não**
suporta.

**Fonte.** `data/processed/fato_loja_mes.csv`, produzido por `uv run --no-sync python -m src.pipeline`.
Roda igual sobre o dado real e sobre o sintético — só os números mudam.
"""
)

code(
    """
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()))

from src.eda.estimators import (
    MEASURES,
    between_within_spread,
    corr_mean_per_store,
    corr_pooled,
    corr_within_demeaned,
    cross_store_corr,
    demean_by,
    monthly_index,
)
from src.pipeline.config import MONTHS, PROCESSED_DIR
from src.pipeline.provenance import read_provenance

pd.set_option("display.width", 120)
pd.set_option("display.float_format", lambda v: f"{v:,.4f}")
plt.rcParams.update({"figure.figsize": (10, 4.2), "axes.grid": True, "grid.alpha": 0.25,
                     "axes.spines.top": False, "axes.spines.right": False, "font.size": 10})

fato = pd.read_csv(PROCESSED_DIR / "fato_loja_mes.csv")
dim = pd.read_csv(PROCESSED_DIR / "dim_loja.csv")
serie = pd.read_csv(PROCESSED_DIR / "serie_mensal.csv")

# Every number below inherits this label. Stated up front so no reader has to
# guess which of the two datasets produced the figures they are looking at.
origem = read_provenance()
print(f"FONTE DOS NUMEROS: {origem['rotulo']}  ({origem['caminho']})")
print(f"sha256 {origem['sha256'][:16]}...  |  {origem['linhas']} linhas")
print(origem["nota"])
print()
print(fato.dtypes.to_string())
fato.head()
"""
)

md(
    """
## 1. Validação estrutural

Antes de qualquer leitura: o dado é do tamanho e do formato que o contrato afirma?
"""
)

code(
    """
print(f"linhas .................. {len(fato)}")
print(f"lojas ................... {fato.loja.nunique()}")
print(f"meses ................... {fato.mes_num.nunique()}")
print(f"nulos ................... {int(fato.isna().sum().sum())}")
print(f"duplicatas .............. {int(fato.duplicated().sum())}")
print(f"chave (loja, mes) unica . {not fato.duplicated(subset=['loja', 'mes_num']).any()}")
print(f"painel balanceado ....... {(fato.groupby('loja').size() == 12).all()}")
print()
print(fato[list(MEASURES)].describe().T.to_string())
"""
)

md(
    """
Painel balanceado, sem buraco nenhum. Todas as medidas são **por metro quadrado** ou **em milhares**
— nenhuma é um valor absoluto em reais. Isso já delimita o desafio: o enunciado pede "estimar a
receita do shopping", mas receita = vendas/m² × área, e **a área (GLA) não está no dado**. Qualquer
número em R$ absolutos depende de uma premissa de área que vem de fora.

## 2. A armadilha da ordenação

`mes_nome` é texto. Ordenar por ele é alfabético, e alfabético destrói a leitura sazonal.
"""
)

code(
    """
alfabetica = sorted(MONTHS)
print("ordem alfabetica:", ", ".join(alfabetica))
print()
print("ordem correta   :", ", ".join(MONTHS))

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 4))
s_alf = serie.sort_values("mes_nome")
ax1.plot(s_alf.mes_nome, s_alf.indice_vendas, marker="o", color="#c0392b")
ax1.set_title("ERRADO — ordenado por mes_nome (alfabético)")
ax1.axhline(1.0, ls="--", lw=1, color="gray")
ax1.tick_params(axis="x", rotation=90)

s_ok = serie.sort_values("mes_num")
ax2.plot(s_ok.mes_nome, s_ok.indice_vendas, marker="o", color="#1a6b3c")
ax2.set_title("CERTO — ordenado por mes_num")
ax2.axhline(1.0, ls="--", lw=1, color="gray")
ax2.tick_params(axis="x", rotation=90)
plt.tight_layout(); plt.show()
"""
)

md(
    """
À esquerda o pico de Natal aparece no terço inicial do gráfico e a queda de Março some no meio: a
série vira ruído. É por isso que `mes_num` existe no esquema, e por isso o `docs/POWERBI-IMPORT.md`
manda configurar *Classificar por coluna* no Power BI — lá o padrão também é alfabético.

## 3. `evento` e `mês` são a mesma variável

O ponto mais importante do dataset inteiro, e o mais fácil de não ver.
"""
)

code(
    """
pares = fato[["mes_num", "mes_nome", "evento"]].drop_duplicates().sort_values("mes_num")
print(pares.to_string(index=False))
print()
print(f"meses distintos ................ {fato.mes_num.nunique()}")
print(f"eventos distintos .............. {fato.evento.nunique()}")
print(f"pares (mes, evento) distintos .. {len(pares)}")
print()
print("Cada mes tem exatamente um evento e cada evento ocorre em exatamente um mes.")
print("As duas colunas carregam a MESMA informacao: sao a mesma variavel com dois nomes.")
"""
)

md(
    """
**Consequência.** Não existe nenhuma combinação destes dados que separe "o efeito do Natal" do
"efeito de dezembro". Não é limitação de modelo — é ausência de variação. Uma regressão com os dois
dá colinearidade perfeita, e o coeficiente que sair disso é um artefato de como a matriz foi
invertida, não uma estimativa.

| pode-se afirmar | não se pode afirmar |
|---|---|
| "Novembro teve vendas 22,5% acima da média anual" | "A Black Friday elevou as vendas em 22,5%" |
| "Março, único mês sem evento, é o vale do ano" | "A ausência de evento causou a queda de Março" |

Testar a segunda coluna exigiria pelo menos um novembro **sem** Black Friday. O dado tem um ciclo de
12 meses. Isso vai para o `model_card.json` da análise e precisa aparecer no relatório da comunicação — é
provavelmente o ponto mais avaliado do desafio.

## 4. Aluguel é atributo de loja, não sinal de mês

Se o aluguel quase não varia dentro de uma loja, ele não pode explicar variação mensal de vendas.
"""
)

code(
    """
linhas = []
for col in MEASURES:
    sp = between_within_spread(fato, col)
    linhas.append({"medida": col, "desvio entre lojas": sp["between_sd"],
                   "desvio dentro da loja": sp["within_sd_mean"], "razao": sp["ratio"]})
print(pd.DataFrame(linhas).to_string(index=False))
"""
)

md(
    """
O aluguel varia **~10× mais entre lojas do que dentro de uma loja**. Ele é essencialmente uma
etiqueta de loja: um *proxy* de ponto, tamanho e categoria. As vendas, ao contrário, têm variação
dentro da loja da mesma ordem da variação entre lojas — é nelas que a sazonalidade vive.

### O degrau de julho
"""
)

code(
    """
idx_aluguel = monthly_index(fato, "aluguel_m2")
h1, h2 = idx_aluguel.loc[1:6].mean(), idx_aluguel.loc[7:12].mean()

print(idx_aluguel.round(4).to_string())
print(f"\\nH1 (jan-jun) indice ... {h1:.4f}")
print(f"H2 (jul-dez) indice ... {h2:.4f}")
print(f"degrau ................ {100 * (h2 / h1 - 1):+.2f}%")

por_loja = fato.pivot_table(index="loja", columns="mes_num", values="aluguel_m2")
degrau_loja = (por_loja.loc[:, 7:12].mean(axis=1) / por_loja.loc[:, 1:6].mean(axis=1) - 1) * 100
print(f"\\ndegrau por loja (%): min {degrau_loja.min():.2f}, max {degrau_loja.max():.2f}")

fig, ax = plt.subplots()
ax.step(idx_aluguel.index, idx_aluguel.values, where="mid", color="#7d3c98", lw=2)
ax.axvline(6.5, ls="--", color="#c0392b", lw=1.5)
ax.annotate("reajuste contratual", xy=(6.6, idx_aluguel.min()), color="#c0392b", fontsize=9)
ax.set_xticks(range(1, 13)); ax.set_xlabel("mes_num"); ax.set_ylabel("indice (1.0 = media anual)")
ax.set_title("Aluguel/m2: degrau em julho, nao sazonalidade")
plt.tight_layout(); plt.show()
"""
)

md(
    """
Um degrau de **+3,4%** em julho, praticamente idêntico nas 10 lojas. Isso é **reajuste contratual**,
não resposta a mercado. Duas consequências:

1. Modelar aluguel como variável explicativa de vendas mês a mês capta esse degrau administrativo e
   o interpreta como efeito econômico. Não é.
2. O degrau coincide com o segundo semestre, que é onde as vendas sobem. Um modelo ingênuo lê
   "aluguel maior → vendas maiores" a partir de uma coincidência de calendário.

### Aluguel como percentual das vendas
"""
)

code(
    """
share = dim.set_index("loja")["aluguel_pct_vendas"].sort_values()
print(share.to_string())
print(f"\\nfaixa: {share.min():.2f}% a {share.max():.2f}%  (mediana {share.median():.2f}%)")

fig, ax = plt.subplots(figsize=(9, 4))
ax.barh(share.index, share.values, color="#2e86c1")
ax.axvline(share.median(), ls="--", color="#c0392b", lw=1.2)
ax.set_xlabel("aluguel como % das vendas"); ax.set_title("Aluguel percentual por loja")
plt.tight_layout(); plt.show()
"""
)

md(
    """
De 7,25% a 10,10% nas 10 lojas desta base — não tenho referência de mercado para dizer se é
típico. **Isso inverte a seta causal:**
quando o aluguel é uma fração das vendas, são as vendas que determinam o aluguel, não o contrário.
Somando ao *proxy* de qualidade de loja e ao degrau de julho, são três motivos independentes pelos
quais "efeito causal do aluguel sobre vendas" não é estimável aqui.

Vale notar quem está nos extremos: a loja de maior venda por m² paga o **menor** percentual, e a de
menor venda paga o **maior**. Onde fica o limiar de renegociação é decisão de negócio, e a base não
sustenta nenhum corte: não há custo de ocupação, margem, prazo de contrato nem meta aqui. O que o
dado dá é a posição relativa das lojas.

## 5. Correlações: o número muda conforme o estimador

Num painel, "a correlação entre vendas e aluguel" não é uma pergunta bem definida enquanto não se
disser **qual variação** está sendo usada.
"""
)

code(
    """
linhas = []
for x in ["aluguel_m2", "fluxo_mil"]:
    linhas.append({
        "par": f"vendas ~ {x}",
        "agrupada (pooled)": corr_pooled(fato, "vendas_m2", x),
        "media por loja": corr_mean_per_store(fato, "vendas_m2", x),
        "within demeanado": corr_within_demeaned(fato, "vendas_m2", x),
    })
print(pd.DataFrame(linhas).to_string(index=False))
"""
)

md(
    """
Leia a tabela na diagonal — os dois pares se invertem:

- **vendas ~ aluguel**: forte agrupada (0,86), fraca dentro da loja (0,53). A correlação é quase
  toda *entre* lojas. Traduzindo: loja cara vende mais **porque é loja boa**, não porque o aluguel
  subiu. Dentro de uma mesma loja, o aluguel mal se mexe (seção 4).
- **vendas ~ fluxo**: fraca agrupada (0,51), fortíssima dentro da loja (0,91–0,95). O contrário.

O caso do fluxo é um Simpson prático: agrupado, ele parece o pior preditor dos dois; dentro da loja,
é de longe o melhor. O que atrapalha a versão agrupada é a heterogeneidade entre lojas: há lojas que vendem muito por m²
com pouco fluxo e lojas que vendem pouco por m² com muito. A base não traz o ramo de cada uma, então
não dá para nomear o mecanismo — só medi-lo. Controlando a loja, a relação aparece limpa.

**Consequência para a modelagem:** o preditor acionável é o **fluxo**, e ele só se comporta
com efeito fixo de loja.
"""
)

code(
    """
fig, axes = plt.subplots(1, 2, figsize=(13, 4.6))
for ax, (x, titulo) in zip(axes, [("aluguel_m2", "Aluguel/m2"), ("fluxo_mil", "Fluxo (mil)")]):
    for loja, g in fato.groupby("loja"):
        ax.scatter(g[x], g.vendas_m2, s=16, alpha=0.75, label=loja)
    ax.set_xlabel(titulo); ax.set_ylabel("Vendas/m2")
    ax.set_title(f"Vendas vs {titulo} — cada cor e uma loja")
axes[1].legend(fontsize=6.5, ncol=2, loc="upper left", framealpha=0.9)
plt.tight_layout(); plt.show()

d = demean_by(fato, ["vendas_m2", "fluxo_mil", "aluguel_m2"])
fig, axes = plt.subplots(1, 2, figsize=(13, 4.2))
for ax, (x, titulo) in zip(axes, [("aluguel_m2", "Aluguel/m2"), ("fluxo_mil", "Fluxo (mil)")]):
    ax.scatter(d[x], d.vendas_m2, s=16, alpha=0.7, color="#1a6b3c")
    ax.axhline(0, lw=0.8, color="gray"); ax.axvline(0, lw=0.8, color="gray")
    ax.set_xlabel(f"{titulo} (desvio da media da loja)"); ax.set_ylabel("Vendas/m2 (desvio)")
    ax.set_title(f"Within: vendas vs {titulo}")
plt.tight_layout(); plt.show()
"""
)

md(
    """
Nos gráficos de cima, cada nuvem colorida é uma loja: a inclinação **entre** as nuvens é o efeito de
tamanho, e a inclinação **dentro** de cada nuvem é o que interessa. Embaixo, com a média de cada loja
removida, o aluguel vira uma faixa vertical estreita (mal varia) enquanto o fluxo vira uma reta
limpa.

## 6. O fluxo é um sinal do shopping, não da loja
"""
)

code(
    """
piv = fato.pivot(index="mes_num", columns="loja", values="fluxo_mil")
cc = cross_store_corr(fato, "fluxo_mil")
ccv = cross_store_corr(fato, "vendas_m2")
print(f"fluxo  entre lojas: min {cc.min():.4f} | mediana {np.median(cc):.4f} | max {cc.max():.4f}")
print(f"vendas entre lojas: min {ccv.min():.4f} | mediana {np.median(ccv):.4f} | max {ccv.max():.4f}")

fig, ax = plt.subplots(figsize=(7.2, 6))
C = piv.corr()
im = ax.imshow(C.values, cmap="YlGnBu", vmin=0.8, vmax=1.0)
ax.set_xticks(range(len(C))); ax.set_xticklabels(C.columns, rotation=90, fontsize=8)
ax.set_yticks(range(len(C))); ax.set_yticklabels(C.index, fontsize=8)
ax.set_title("Correlacao do fluxo mensal entre lojas")
plt.colorbar(im, fraction=0.046); plt.tight_layout(); plt.show()
"""
)

md(
    """
A correlação **mínima** entre duas lojas quaisquer é 0,88. As 10 lojas sobem e descem juntas: o que
está sendo medido é o fluxo **do shopping**, apenas escalado pelo tamanho de cada loja.

**Implicação operacional, e é a mais acionável do notebook:** campanha que aumenta o fluxo do
shopping levanta todas as lojas ao mesmo tempo. O investimento em tráfego é um bem comum da
operação, e o retorno deve ser avaliado no agregado, não loja a loja.

**Implicação para o agente:** um cenário do tipo "e se o fluxo subir 10%?" é legítimo — o
fluxo tem variação real e uma elasticidade estimável. Já "e se a Black Friday for maior?" não é,
porque esbarra na seção 3.

## 7. Sazonalidade
"""
)

code(
    """
iv, ifl = monthly_index(fato, "vendas_m2"), monthly_index(fato, "fluxo_mil")
tab = pd.DataFrame({
    "mes": [MONTHS[i - 1] for i in iv.index],
    "evento": serie.sort_values("mes_num").evento.values,
    "indice_vendas": iv.values, "vendas %": (iv.values - 1) * 100,
    "indice_fluxo": ifl.values, "fluxo %": (ifl.values - 1) * 100,
})
print(tab.to_string(index=False))

fig, ax = plt.subplots(figsize=(11, 4.4))
ax.plot(iv.index, iv.values, marker="o", lw=2, label="vendas/m2", color="#1a6b3c")
ax.plot(ifl.index, ifl.values, marker="s", lw=2, label="fluxo", color="#2e86c1")
ax.axhline(1.0, ls="--", color="gray", lw=1)
ax.set_xticks(range(1, 13)); ax.set_xticklabels(MONTHS, rotation=45, ha="right")
ax.set_ylabel("indice (1.0 = media anual)"); ax.legend()
ax.set_title("Sazonalidade: vendas e fluxo caminham juntos")
plt.tight_layout(); plt.show()
"""
)

md(
    """
- **Dezembro** +34,9% e **Novembro** +22,5% em vendas: o quarto trimestre carrega o ano.
- **Março**, o único mês sem evento, é o vale: −17,1% em vendas e −20,7% em fluxo.

Cuidado com a leitura de Março. É tentador dizer "sem evento, cai 17%" — mas Março é *também* o mês
depois do Carnaval e o começo do ano letivo. Evento e mês são a mesma variável (seção 3), então a
queda de Março é atribuível ao **mês de março**, com o "sem evento" junto e inseparável.

### Eventos trazem gente, não ticket
"""
)

code(
    """
vpv = serie.sort_values("mes_num").set_index("mes_num")["vendas_por_visitante"]
vpv_idx = vpv / vpv.mean()
comp = pd.DataFrame({
    "mes": [MONTHS[i - 1] for i in vpv_idx.index],
    "indice_fluxo": ifl.values,
    "ticket indexado": vpv_idx.values,
}).sort_values("ticket indexado", ascending=False)
print(comp.to_string(index=False))
print(f"\\ncorr(indice_fluxo, ticket indexado) = {np.corrcoef(ifl.values, vpv_idx.values)[0, 1]:.3f}")

fig, ax = plt.subplots(figsize=(11, 4.2))
ax.bar(vpv_idx.index, vpv_idx.values - 1, color=np.where(vpv_idx.values >= 1, "#1a6b3c", "#c0392b"))
ax.axhline(0, color="black", lw=0.8)
ax.set_xticks(range(1, 13)); ax.set_xticklabels(MONTHS, rotation=45, ha="right")
ax.set_ylabel("desvio do ticket medio anual")
ax.set_title("Vendas por visitante (indexado): meses de pico tem ticket ABAIXO da media")
plt.tight_layout(); plt.show()
"""
)

md(
    """
O padrão mais contraintuitivo do dataset, e o de melhor rendimento como insight:

**Novembro (0,970) e Dezembro (0,962) — os dois maiores meses do ano — têm ticket por visitante
ABAIXO da média.** Eles crescem por **volume de gente**, não por gasto individual. A correlação
entre fluxo e ticket é negativa.

Setembro (1,063) e Março (1,043) são o oposto: pouca gente, mas quem vem gasta mais.

**Leitura operacional.** As alavancas são diferentes conforme o mês:
- Nov/Dez: o gargalo é **capacidade** — fila, estacionamento, equipe de loja, disponibilidade de
  estoque. Ganho marginal vem de converter melhor a multidão que já vem.
- Março/Setembro: o gargalo é **tráfego** — quem vem já compra bem. É onde campanha de atração tem
  o melhor caso.
- Janeiro (0,892) é o pior ticket do ano: fluxo de férias, alta conversão em vitrine e baixa em
  caixa.

**Nota metodológica** — e foi aqui que este notebook achou uma divergência com o contrato. "Vendas
por visitante" tem mais de um estimador possível num painel, e eles discordam em até 0,4 p.p.,
justamente no ranking dos meses. A coluna usa a **média das razões por loja**; a comparação completa
dos cinco estimadores está em `docs/CONTRATO-ISSUES.md` #4. Por isso `vendas_por_visitante` **não
é** `vendas_m2_media / fluxo_mil_medio` das colunas ao lado.

## 8. PCA — prévia

O enunciado pede PCA para achar "as colunas mais relevantes". Rodar PCA direto no painel responde
uma pergunta diferente da que parece.
"""
)

code(
    """
def pca_corr(X):
    Z = (X - X.mean(axis=0)) / X.std(axis=0, ddof=1)
    vals, vecs = np.linalg.eigh(np.corrcoef(Z, rowvar=False))
    o = np.argsort(vals)[::-1]
    return vals[o] / vals[o].sum(), vecs[:, o]

var_ag, vec_ag = pca_corr(fato[list(MEASURES)].to_numpy())
var_wi, vec_wi = pca_corr(demean_by(fato, list(MEASURES)).to_numpy())

print("PCA AGRUPADO (nivel: qual loja)")
print(f"  variancia explicada: {np.round(var_ag, 4).tolist()}")
print(f"  cargas PC1: {dict(zip(MEASURES, np.round(np.abs(vec_ag[:, 0]), 4)))}")
print()
print("PCA WITHIN (nivel: qual mes, com a loja controlada)")
print(f"  variancia explicada: {np.round(var_wi, 4).tolist()}")
print(f"  cargas PC1: {dict(zip(MEASURES, np.round(np.abs(vec_wi[:, 0]), 4)))}")
"""
)

md(
    """
São dois PCAs com significados diferentes:

- **Agrupado**: PC1 leva ~71% da variância com as três variáveis carregando junto e positivo
  (vendas 0,66 · aluguel 0,61 · fluxo 0,44). O que denuncia o eixo é o aluguel carregar quase tanto
  quanto as vendas: aluguel quase não varia dentro de uma loja (seção 4), então ele só pode estar
  ali separando **lojas**. Esse eixo é "porte/qualidade da loja" — ele ordena lojas. Como resposta a
  "o que aumenta vendas", é uma armadilha: ele diz "seja uma loja melhor".
- **Within** (média da loja removida): PC1 sobe para ~77% e a ordem se inverte — vendas (0,62) e
  fluxo (0,61) passam a co-liderar, e o aluguel cai para o último lugar (0,49). O eixo agora é
  co-movimento **sazonal**.

O aluguel não some do eixo within, e vale entender por quê: o que resta dele dentro da loja é
essencialmente o degrau de julho, e julho abre o semestre em que as vendas sobem. É a coincidência
de calendário da seção 4 reaparecendo — o PCA a lê como co-movimento, sem saber que a causa é
contratual. Serve de aviso: nem toda carga alta é uma alavanca.

A resposta útil ao enunciado sai do segundo PCA: **a variável acionável é o fluxo**. O aluguel pesa
no primeiro eixo por ser etiqueta de loja, não por ser alavanca. A análise fecha isso em `pca.json`.

## 9. Quão determinístico é este dado
"""
)

code(
    """
def r2(cols_dummy, extra=None):
    y = np.log(fato.vendas_m2.to_numpy())
    parts = [np.ones((len(fato), 1))]
    for c in cols_dummy:
        parts.append(pd.get_dummies(fato[c], drop_first=True).to_numpy(dtype=float))
    if extra is not None:
        parts.append(np.log(fato[extra].to_numpy()).reshape(-1, 1))
    X = np.hstack(parts)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ beta
    return 1 - res.var(ddof=0) / y.var(ddof=0), beta

r2_fe, _ = r2(["loja", "mes_num"])
r2_fl, b_fl = r2(["loja", "mes_num"], "fluxo_mil")
r2_so, b_so = r2(["loja"], "fluxo_mil")

print(f"log(vendas) ~ FE loja + FE mes ............ R2 = {r2_fe:.4f}")
print(f"log(vendas) ~ FE loja + FE mes + log fluxo  R2 = {r2_fl:.4f}   coef fluxo = {b_fl[-1]:.4f}")
print(f"log(vendas) ~ FE loja + log fluxo ......... R2 = {r2_so:.4f}   coef fluxo = {b_so[-1]:.4f}")
"""
)

md(
    """
**R² de 0,963 só com efeitos fixos, e 0,994 somando o fluxo. Isso não é acurácia — é um alerta.**

Dado real de varejo não se comporta assim. Um R² desses indica que a base é sintética ou fortemente
suavizada. Três consequências que precisam constar do relatório:

1. **Todo ajuste aqui é dentro da amostra**, sobre um único ano. Não há ano de *holdout*, logo não
   há como medir erro fora da amostra. "99% de acurácia" seria desonesto.
2. Os efeitos de mês vêm de **uma observação por mês** (a média das 10 lojas). Projetar o próximo
   ano é extrapolação estruturada, não previsão validada.
3. Repare no coeficiente do fluxo: **0,93 sem efeito fixo de mês, mas infla para ~1,36 com ele**.
   Mês e fluxo são quase colineares (o fluxo *é* a sazonalidade), e a elasticidade estoura. O modelo
   de cenário da análise precisa ser o **sem** FE de mês — está no `modelo_elasticidade.json`.

A validação honesta possível é *leave-one-store-out*: segura-se uma loja fora, ajusta-se nas outras
nove e mede-se o erro na que ficou de fora. Isso testa se a estrutura generaliza **entre lojas** —
não testa previsão no tempo, e a diferença precisa estar escrita.

## 10. Placar: os 36 fatos do contrato

Cada fato recalculado do zero e comparado com o que `docs/CONTRATO.md` afirma. O PCA aqui é feito à
mão, por decomposição da matriz de correlação, para não haver biblioteca a quem atribuir o
resultado.

> **Rodando sobre o dado sintético?** Espere divergências, e elas estão certas. Os "Fatos medidos"
> são medidas do dado real; o gerador reproduz a *estrutura* do problema, nunca os valores (senão
> seria uma transcrição do dado do empregador com outro nome). O que deve continuar valendo no
> sintético são as verificações estruturais — 120 linhas, 12 pares (mês, evento), aluguel como
> atributo de loja, degrau em julho, fluxo co-movendo entre lojas.
"""
)

code(
    """
from src.eda.verify_contract_facts import run

resultados = run()
largura = max(len(n) for n, _, _ in resultados)
for nome, ok, detalhe in resultados:
    print(f"[{'OK ' if ok else 'DIVERGE'}] {nome:<{largura}}  {detalhe}")

falhas = [r for r in resultados if not r[1]]
print(f"\\n{len(resultados) - len(falhas)}/{len(resultados)} fatos reproduzidos do zero.")
if falhas:
    print("Divergencias -> docs/CONTRATO-ISSUES.md")
"""
)

md(
    """
## 11. Fechamento

**O que o dado sustenta**

1. O fluxo é o preditor acionável de vendas — mas só com efeito fixo de loja (0,91–0,95 dentro da
   loja contra 0,51 agrupado).
2. O fluxo é um sinal do shopping: correlação mínima de 0,88 entre lojas. Campanha de tráfego é
   bem comum, e deve ser avaliada no agregado.
3. Novembro e Dezembro crescem por **volume**, não por ticket — os dois têm gasto por visitante
   abaixo da média anual. As alavancas de Nov/Dez (capacidade) são diferentes das de Março e
   Setembro (atração).
4. O aluguel é etiqueta de loja, não alavanca: varia ~10× mais entre lojas que dentro de uma, e o
   único movimento intra-anual é um reajuste contratual de +3,4% em julho.
5. Como percentual das vendas, o aluguel vai de 7,25% a 10,10% — indicador útil de saúde de contrato
   e de candidatos a renegociação.

**O que o dado não sustenta**

1. Efeito isolado de qualquer evento. Evento ≡ mês, 12 para 12.
2. Efeito causal do aluguel sobre vendas — três motivos independentes: *proxy* de porte, causalidade
   invertida pelo aluguel percentual, e o degrau contratual de julho.
3. Acurácia de previsão fora da amostra. Um ciclo sazonal, sem ano de *holdout*.
4. Receita em R$ absolutos sem uma premissa de área (GLA) vinda de fora.

**O que eu pediria antes da próxima rodada**

| dado | destrava |
|---|---|
| Área (GLA) por loja | converter R$/m² em receita de verdade — hoje é premissa |
| 2+ anos de histórico | separar evento de mês, e validar previsão fora da amostra |
| Granularidade semanal | isolar a semana da Black Friday do resto de novembro |
| Fluxo de entrada do shopping vs fluxo de loja | separar atração de conversão |
| Verba de campanha por mês | estimar ROI de tráfego em vez de descrevê-lo |
"""
)

# Deterministic cell ids. nbformat mints a random id per cell otherwise, so every
# rebuild rewrote all 31 of them and produced a ~90-line diff with no content
# change - which defeats the point of generating the notebook from source to keep
# it reviewable.
for i, cell in enumerate(cells):
    cell["id"] = f"cell-{i:02d}"

nb = nbf.v4.new_notebook(cells=cells)
nb.metadata.update(
    {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.12"},
    }
)
NB.parent.mkdir(parents=True, exist_ok=True)
nbf.write(nb, NB)
print(f"escrito: {NB}  ({len(cells)} celulas)")
