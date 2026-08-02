"""The fact book: every number allowed to appear in a CH-4 deliverable, with its provenance.

Rules this module encodes:

1. A figure exists only if a file backs it. Facts read CH-1 CSVs and CH-2 JSONs; nothing is typed
   in by hand.
2. When CH-2 publishes a figure, CH-2's value wins. CH-4 recomputes it only to *check* CH-2, never
   to quietly replace it.
3. Correlations computed here always name the estimator, because pooled, mean-of-within-store and
   demeaned-within give three different numbers from the same data and a sharp reviewer recomputes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable

from . import fmt
from .sources import FonteAusente, detectar_fonte, read_csv, read_json

MESES = {
    1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril", 5: "Maio", 6: "Junho",
    7: "Julho", 8: "Agosto", 9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro",
}


# ---------------------------------------------------------------- estatística (stdlib apenas)

def mean(values):
    values = list(values)
    return sum(values) / len(values)


def sd(values, ddof: int = 1) -> float:
    values = list(values)
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (len(values) - ddof))


def pearson(xs, ys) -> float:
    xs, ys = list(xs), list(ys)
    mx, my = mean(xs), mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return num / den


def by_store(rows) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for row in rows:
        out.setdefault(row["loja"], []).append(row)
    return out


def corr_pooled(rows, a: str, b: str) -> float:
    """All 120 observations thrown together — mixes differences between stores with movement inside them."""
    return pearson([r[a] for r in rows], [r[b] for r in rows])


def corr_within_mean(rows, a: str, b: str) -> float:
    """Correlate inside each store, then average the 10 correlations. Equal weight per store."""
    return mean([pearson([r[a] for r in g], [r[b] for r in g]) for g in by_store(rows).values()])


def corr_within_demeaned(rows, a: str, b: str) -> float:
    """Subtract each store's own mean, then correlate the pooled residuals. Equal weight per observation."""
    xs, ys = [], []
    for group in by_store(rows).values():
        ma, mb = mean(r[a] for r in group), mean(r[b] for r in group)
        xs.extend(r[a] - ma for r in group)
        ys.extend(r[b] - mb for r in group)
    return pearson(xs, ys)


# ---------------------------------------------------------------- registro de fatos

@dataclass(frozen=True)
class Fato:
    nome: str
    valor: Any
    texto: str
    fonte: str
    estimador: str | None = None


_REGISTRO: dict[str, Callable[["Livro"], Fato]] = {}


def fato(nome: str):
    def wrap(fn):
        _REGISTRO[nome] = fn
        return fn
    return wrap


class Livro:
    """Lazily loads sources and memoises facts. Ask for a token, get a Fato or FonteAusente."""

    def __init__(self):
        self._cache: dict[str, Any] = {}
        self._fatos: dict[str, Fato] = {}

    # --- acesso às fontes -------------------------------------------------
    def _load(self, key, loader):
        if key not in self._cache:
            self._cache[key] = loader(key)
        return self._cache[key]

    @property
    def fato_rows(self):
        return self._load("fato", read_csv)

    @property
    def dim(self):
        return self._load("dim", read_csv)

    @property
    def serie(self):
        return self._load("serie", read_csv)

    @property
    def sazonal(self):
        return self._load("sazonal", read_json)

    @property
    def elast(self):
        return self._load("elasticidade", read_json)

    @property
    def pca(self):
        return self._load("pca", read_json)

    @property
    def card(self):
        return self._load("model_card", read_json)

    @property
    def areas(self):
        return self._load("areas", read_json)

    @property
    def insights(self):
        return self._load("insights", read_json)

    @property
    def validacao(self):
        return self._load("validacao", read_json)

    @property
    def diag(self):
        return self._load("diag_aluguel", read_json)

    def cenario(self, lift_pct: float) -> dict:
        """A row of CH-2's March scenario grid. CH-2 owns this number; CH-4 only reads it."""
        for linha in self.insights["cenario_marco"]["grade"]:
            if abs(float(linha["lift_fluxo_pct"]) - lift_pct) < 1e-9:
                return linha
        raise ValueError(
            f"lift de {lift_pct}% não está na grade de insights.json — "
            f"disponíveis: {[l['lift_fluxo_pct'] for l in self.insights['cenario_marco']['grade']]}"
        )

    # --- atalhos ----------------------------------------------------------
    def mes(self, n: int) -> dict:
        for row in self.serie:
            if int(row["mes_num"]) == n:
                return row
        raise ValueError(f"mês {n} ausente em serie_mensal.csv")

    def loja(self, nome: str) -> dict:
        for row in self.dim:
            if row["loja"] == nome:
                return row
        raise ValueError(f"loja {nome!r} ausente em dim_loja.csv")

    def area(self, nome: str) -> float:
        lojas = self.areas["lojas"]
        if nome not in lojas:
            raise ValueError(
                f"loja {nome!r} não está em config/store_areas.json — a premissa de área precisa "
                f"cobrir todas as lojas, senão a receita em R$ fica incompleta em silêncio"
            )
        return float(lojas[nome]["area_m2"])

    # --- resolução --------------------------------------------------------
    def get(self, nome: str) -> Fato:
        if nome not in self._fatos:
            if nome not in _REGISTRO:
                raise KeyError(nome)
            self._fatos[nome] = _REGISTRO[nome](self)
        return self._fatos[nome]

    def texto(self, nome: str) -> str:
        return self.get(nome).texto

    def tokens(self) -> list[str]:
        return sorted(_REGISTRO)


F1 = "data/processed/fato_loja_mes.csv (fundação)"
F2 = "data/processed/dim_loja.csv (fundação)"
F3 = "data/processed/serie_mensal.csv (fundação)"
J_EL = "reports/modelo_elasticidade.json (análise)"
J_SZ = "reports/modelo_sazonal.json (análise)"
J_PCA = "reports/pca.json (análise)"
J_IN = "reports/insights.json (análise)"
J_VL = "reports/validacao.json (análise)"
J_DG = "reports/diagnostico_aluguel.json (análise)"
CFG = "config/store_areas.json (comunicação, premissa)"


# ---------------------------------------------------------------- 0. procedência da base

@fato("proveniencia")
def _(l):
    """A frase de proveniência que vai no cabeçalho do relatório e no rodapé dos outros artefatos.

    Gerada, não digitada: é detectada comparando o que a CH-1 produziu contra o sintético
    versionado, então não tem como dessincronizar do artefato em que está impressa.
    """
    chave, frase = detectar_fonte()
    return Fato("proveniencia", chave, frase,
                f"detectado comparando {F1} com data/synthetic/base_shopping_synthetic.csv")


@fato("proveniencia_curta")
def _(l):
    chave, _ = detectar_fonte()
    curta = {
        "real": "base do empregador (não versionada) — uma reprodução pública roda sobre o "
                "sintético e dá valores próximos, não idênticos",
        "sintetico": "substituto sintético versionado — valores próximos, não idênticos aos da "
                     "entrega feita sobre a base do empregador",
        "ausente": "fonte indeterminada: os dados processados não existem",
    }[chave]
    return Fato("proveniencia_curta", chave, curta,
                f"detectado comparando {F1} com data/synthetic/base_shopping_synthetic.csv")


# ---------------------------------------------------------------- A. sazonalidade

def _delta_indice(livro: Livro, mes: int, coluna: str) -> float:
    """indice_* já vem normalizado pela média anual em serie_mensal.csv; 1.0 é a média."""
    return livro.mes(mes)[coluna] - 1.0


@fato("marco_vendas_delta")
def _(l):
    v = _delta_indice(l, 3, "indice_vendas")
    return Fato("marco_vendas_delta", v, fmt.delta_pct(v), f"{F3}, indice_vendas do mês 3 menos 1")


@fato("marco_fluxo_delta")
def _(l):
    v = _delta_indice(l, 3, "indice_fluxo")
    return Fato("marco_fluxo_delta", v, fmt.delta_pct(v), f"{F3}, indice_fluxo do mês 3 menos 1")


@fato("dez_vendas_delta")
def _(l):
    v = _delta_indice(l, 12, "indice_vendas")
    return Fato("dez_vendas_delta", v, fmt.delta_pct(v), f"{F3}, indice_vendas do mês 12 menos 1")


@fato("nov_vendas_delta")
def _(l):
    v = _delta_indice(l, 11, "indice_vendas")
    return Fato("nov_vendas_delta", v, fmt.delta_pct(v), f"{F3}, indice_vendas do mês 11 menos 1")


def _vpv_indice(livro: Livro) -> dict[int, float]:
    """Vendas por visitante, indexada pela média anual. Derivada: serie_mensal traz o nível, não o índice."""
    base = mean(r["vendas_por_visitante"] for r in livro.serie)
    return {int(r["mes_num"]): r["vendas_por_visitante"] / base for r in livro.serie}


def _vpv_fato(nome: str, mes: int):
    @fato(nome)
    def _(l, _mes=mes, _nome=nome):
        v = _vpv_indice(l)[_mes]
        return Fato(
            _nome, v, fmt.num(v, 3),
            f"{F3}, vendas_por_visitante do mês {_mes} dividida pela média dos 12 meses",
        )


for _nome, _mes in [
    ("vpv_idx_jan", 1), ("vpv_idx_mar", 3), ("vpv_idx_set", 9),
    ("vpv_idx_nov", 11), ("vpv_idx_dez", 12),
]:
    _vpv_fato(_nome, _mes)


@fato("marco_evento")
def _(l):
    v = l.mes(3)["evento"]
    return Fato("marco_evento", v, str(v), f"{F3}, coluna evento do mês 3")


# ---------------------------------------------------------------- B. lojas

@fato("aluguel_pct_min")
def _(l):
    row = min(l.dim, key=lambda r: r["aluguel_pct_vendas"])
    return Fato("aluguel_pct_min", row["aluguel_pct_vendas"],
                fmt.pct_pts(row["aluguel_pct_vendas"]), f"{F2}, menor aluguel_pct_vendas")


@fato("aluguel_pct_min_loja")
def _(l):
    row = min(l.dim, key=lambda r: r["aluguel_pct_vendas"])
    return Fato("aluguel_pct_min_loja", row["loja"], row["loja"], f"{F2}, loja de menor aluguel_pct_vendas")


@fato("aluguel_pct_max")
def _(l):
    row = max(l.dim, key=lambda r: r["aluguel_pct_vendas"])
    return Fato("aluguel_pct_max", row["aluguel_pct_vendas"],
                fmt.pct_pts(row["aluguel_pct_vendas"]), f"{F2}, maior aluguel_pct_vendas")


@fato("aluguel_pct_max_loja")
def _(l):
    row = max(l.dim, key=lambda r: r["aluguel_pct_vendas"])
    return Fato("aluguel_pct_max_loja", row["loja"], row["loja"], f"{F2}, loja de maior aluguel_pct_vendas")


@fato("aluguel_pct_medio")
def _(l):
    # Média simples entre lojas. Os mandatos citam "≈8,5%", que só aparece ponderando pela área
    # suposta — isto é, citando uma premissa da CH-4 como se fosse medida. Ver #8(b) em
    # docs/_processo/CONTRATO-ISSUES.md. A coluna já vem em pontos percentuais (#6 da CH-1).
    v = mean(r["aluguel_pct_vendas"] for r in l.dim)
    return Fato("aluguel_pct_medio", v, fmt.pct_pts(v, 1),
                f"{F2}, média simples de aluguel_pct_vendas nas 10 lojas",
                "média simples entre lojas")


@fato("vendas_m2_media_mensal")
def _(l):
    v = mean(r["vendas_m2"] for r in l.fato_rows)
    return Fato("vendas_m2_media_mensal", v, fmt.brl(v), f"{F1}, média de vendas_m2 nas 120 linhas")


@fato("vendas_m2_total")
def _(l):
    v = sum(r["vendas_m2"] for r in l.fato_rows)
    return Fato("vendas_m2_total", v, fmt.brl(v),
                f"{F1}, soma de vendas_m2 nas 120 linhas — é a âncora do teste de importação")


@fato("fluxo_total")
def _(l):
    v = sum(r["fluxo_mil"] for r in l.fato_rows)
    return Fato("fluxo_total", v, fmt.num(v, 2) + " mil", f"{F1}, soma de fluxo_mil nas 120 linhas")


@fato("joias_fluxo_mil")
def _(l):
    v = l.loja("Joias Elegance")["fluxo_mil_medio"]
    return Fato("joias_fluxo_mil", v, fmt.num(v, 2) + " mil", f"{F2}, fluxo_mil_medio de Joias Elegance")


@fato("joias_vendas_m2")
def _(l):
    v = l.loja("Joias Elegance")["vendas_m2_media"]
    return Fato("joias_vendas_m2", v, fmt.brl(v), f"{F2}, vendas_m2_media de Joias Elegance")


@fato("joias_fluxo_posicao")
def _(l):
    ordenado = sorted(l.dim, key=lambda r: r["fluxo_mil_medio"])
    pos = [r["loja"] for r in ordenado].index("Joias Elegance") + 1
    return Fato("joias_fluxo_posicao", pos, f"{pos}º", f"{F2}, posição de Joias Elegance em fluxo_mil_medio (menor para maior)")


@fato("joias_vendas_posicao")
def _(l):
    ordenado = sorted(l.dim, key=lambda r: -r["vendas_m2_media"])
    pos = [r["loja"] for r in ordenado].index("Joias Elegance") + 1
    return Fato("joias_vendas_posicao", pos, f"{pos}º", f"{F2}, posição de Joias Elegance em vendas_m2_media (maior para menor)")


# ---------------------------------------------------------------- C. correlações (CH-4 recomputa, nomeando o estimador)

def _corr_fato(nome: str, a: str, b: str, modo: str):
    calc = {"pooled": corr_pooled, "media": corr_within_mean, "demean": corr_within_demeaned}[modo]
    rotulo = {
        "pooled": ("agrupado (todas as 120 observações juntas)", "agrupado"),
        "media": ("dentro da loja, média das 10 correlações por loja", "within — média por loja"),
        "demean": ("dentro da loja, correlação dos resíduos demeanados por loja", "within — demeanado"),
    }[modo]

    @fato(nome)
    def _(l, _a=a, _b=b, _calc=calc, _rot=rotulo, _nome=nome):
        v = _calc(l.fato_rows, _a, _b)
        return Fato(_nome, v, fmt.ratio(v), f"{F1}, correlação de Pearson {_a}~{_b}, {_rot[0]}", _rot[1])


for _n, _a, _b, _m in [
    ("corr_aluguel_pooled", "vendas_m2", "aluguel_m2", "pooled"),
    ("corr_aluguel_within_media", "vendas_m2", "aluguel_m2", "media"),
    ("corr_aluguel_within_demean", "vendas_m2", "aluguel_m2", "demean"),
    ("corr_fluxo_pooled", "vendas_m2", "fluxo_mil", "pooled"),
    ("corr_fluxo_within_media", "vendas_m2", "fluxo_mil", "media"),
    ("corr_fluxo_within_demean", "vendas_m2", "fluxo_mil", "demean"),
]:
    _corr_fato(_n, _a, _b, _m)


def _corr_fluxo_por_loja(livro: Livro) -> dict[str, float]:
    return {
        loja: pearson([r["vendas_m2"] for r in g], [r["fluxo_mil"] for r in g])
        for loja, g in by_store(livro.fato_rows).items()
    }


@fato("corr_fluxo_loja_min")
def _(l):
    v = min(_corr_fluxo_por_loja(l).values())
    return Fato("corr_fluxo_loja_min", v, fmt.num(v, 2), f"{F1}, menor correlação vendas~fluxo entre as 10 lojas", "por loja")


@fato("corr_fluxo_loja_max")
def _(l):
    v = max(_corr_fluxo_por_loja(l).values())
    return Fato("corr_fluxo_loja_max", v, fmt.num(v, 2), f"{F1}, maior correlação vendas~fluxo entre as 10 lojas", "por loja")


@fato("sd_aluguel_entre")
def _(l):
    v = sd([mean(r["aluguel_m2"] for r in g) for g in by_store(l.fato_rows).values()])
    return Fato("sd_aluguel_entre", v, fmt.num(v, 2), f"{F1}, desvio-padrão das médias de aluguel_m2 por loja")


@fato("sd_aluguel_dentro")
def _(l):
    # Média dos desvios por loja, e não o desvio dos resíduos agrupados: é a variante que reproduz
    # o 2,67 publicado no contrato. Ver #8(a) em docs/_processo/CONTRATO-ISSUES.md — as variantes vão de
    # 2,62 a 2,72 e nenhuma conclusão muda, mas duas lanes citando números diferentes, sim.
    v = mean(sd([r["aluguel_m2"] for r in g]) for g in by_store(l.fato_rows).values())
    return Fato("sd_aluguel_dentro", v, fmt.num(v, 2),
                f"{F1}, média dos desvios-padrão de aluguel_m2 calculados dentro de cada loja",
                "média dos desvios por loja (ddof=1)")


@fato("sd_aluguel_razao")
def _(l):
    v = l.get("sd_aluguel_entre").valor / l.get("sd_aluguel_dentro").valor
    return Fato("sd_aluguel_razao", v, fmt.num(v, 1) + "×",
                "razão entre sd_aluguel_entre e sd_aluguel_dentro",
                "ambos na variante do contrato")


@fato("degrau_julho")
def _(l):
    base = mean(r["aluguel_m2"] for r in l.fato_rows)
    h1 = mean(r["aluguel_m2"] for r in l.fato_rows if r["mes_num"] <= 6) / base
    h2 = mean(r["aluguel_m2"] for r in l.fato_rows if r["mes_num"] >= 7) / base
    v = h2 / h1 - 1
    return Fato("degrau_julho", v, fmt.delta_pct(v, 2),
                f"{F1}, aluguel_m2 médio do 2º semestre sobre o do 1º semestre, ambos indexados pela média anual")


# ---------------------------------------------------------------- D. modelos da CH-2

@fato("elasticidade")
def _(l):
    v = float(l.elast["elasticidade"])
    return Fato("elasticidade", v, fmt.ratio(v, 2), f"{J_EL}, campo elasticidade")


@fato("elasticidade_ic95")
def _(l):
    low, high = l.elast["ic95"]
    return Fato("elasticidade_ic95", (low, high), fmt.interval(float(low), float(high)), f"{J_EL}, campo ic95")


@fato("elasticidade_com_fe_mes")
def _(l):
    # The specification that must NOT be the headline: FE de mês together with
    # log(fluxo). CH-2 publishes it precisely so the warning can be a measured
    # number instead of a claim, so the report must not hardcode it either.
    v = float(l.elast["elasticidade_com_fe_mes"])
    return Fato("elasticidade_com_fe_mes", v, fmt.ratio(v, 2),
                f"{J_EL}, campo elasticidade_com_fe_mes (especificação colinear, não é a manchete)")


@fato("r2_condicional")
def _(l):
    v = float(l.elast["r2"])
    return Fato("r2_condicional", v, fmt.ratio(v), f"{J_EL}, campo r2 (dentro da amostra)")


@fato("r2_sazonal")
def _(l):
    v = float(l.sazonal["r2_in_sample"])
    return Fato("r2_sazonal", v, fmt.ratio(v), f"{J_SZ}, campo r2_in_sample (dentro da amostra)")


@fato("loso_mae")
def _(l):
    v = float(l.sazonal["validacao"]["mae_pct"])
    return Fato("loso_mae", v, fmt.pct_pts(v, 1), f"{J_SZ}, validacao.mae_pct ({l.sazonal['validacao']['metodo']})")


@fato("loso_metodo")
def _(l):
    v = l.sazonal["validacao"]["metodo"]
    return Fato("loso_metodo", v, str(v), f"{J_SZ}, validacao.metodo")


@fato("pca_pc1_var")
def _(l):
    v = float(l.pca["agrupado"]["var_explicada"][0])
    return Fato("pca_pc1_var", v, fmt.pct(v, 0), f"{J_PCA}, agrupado.var_explicada[0]")


@fato("pca_pc1_cargas")
def _(l):
    cargas = l.pca["agrupado"]["cargas_pc1"]
    texto = ", ".join(f"{k.replace('_', '/')} {fmt.num(float(v), 2)}" for k, v in cargas.items())
    return Fato("pca_pc1_cargas", cargas, texto, f"{J_PCA}, agrupado.cargas_pc1")


@fato("pca_within_pc1_var")
def _(l):
    v = float(l.pca["within"]["var_explicada"][0])
    return Fato("pca_within_pc1_var", v, fmt.pct(v, 0), f"{J_PCA}, within.var_explicada[0]")


@fato("pca_within_pc1_cargas")
def _(l):
    cargas = l.pca["within"]["cargas_pc1"]
    texto = ", ".join(f"{k.replace('_', '/')} {fmt.num(float(v), 2)}" for k, v in cargas.items())
    return Fato("pca_within_pc1_cargas", cargas, texto, f"{J_PCA}, within.cargas_pc1")


# ---------------------------------------------------------------- E. cenário de campanha em março

CENARIO_FLUXO = 0.10


@fato("cenario_fluxo_delta")
def _(l):
    return Fato("cenario_fluxo_delta", CENARIO_FLUXO, fmt.delta_pct(CENARIO_FLUXO, 0),
                "premissa de cenário da comunicação: aumento de fluxo que a campanha precisa entregar")


@fato("cenario_vendas_delta")
def _(l):
    # A CH-2 publica a grade do cenário em insights.json. Quando a CH-2 publica, o valor da CH-2
    # vale — a CH-4 recomputa em conferencias() só para checar, nunca para substituir.
    v = float(l.cenario(CENARIO_FLUXO * 100)["ganho_vendas_pct"]) / 100
    return Fato("cenario_vendas_delta", v, fmt.delta_pct(v),
                f"{J_IN}, cenario_marco.grade, linha de lift {fmt.pct(CENARIO_FLUXO, 0)}, campo ganho_vendas_pct")


@fato("marco_vendas_m2")
def _(l):
    v = l.mes(3)["vendas_m2_media"]
    return Fato("marco_vendas_m2", v, fmt.brl(v), f"{F3}, vendas_m2_media do mês 3")


@fato("area_total")
def _(l):
    v = sum(l.area(r["loja"]) for r in l.dim)
    return Fato("area_total", v, fmt.num(v, 0) + " m²", f"{CFG}, soma das áreas das 10 lojas")


def _receita_lojas_mes(livro: Livro, mes: int) -> float:
    return sum(r["vendas_m2"] * livro.area(r["loja"]) for r in livro.fato_rows if int(r["mes_num"]) == mes)


@fato("cenario_ganho_marco")
def _(l):
    base = _receita_lojas_mes(l, 3)
    v = base * l.get("cenario_vendas_delta").valor
    return Fato("cenario_ganho_marco", v, fmt.brl_compact(v),
                f"receita das lojas em março ({F1} × {CFG}) multiplicada por cenario_vendas_delta")


@fato("cenario_ganho_marco_m2")
def _(l):
    v = float(l.cenario(CENARIO_FLUXO * 100)["ganho_r$_por_m2"])
    return Fato("cenario_ganho_marco_m2", v, fmt.brl(v),
                f"{J_IN}, cenario_marco.grade, linha de lift {fmt.pct(CENARIO_FLUXO, 0)}, campo ganho_r$_por_m2 "
                f"— medida em R$/m², não depende da premissa de área")


@fato("cenario_joias_ganho_m2")
def _(l):
    v = float(l.insights["cenario_marco"]["ganho_r$_por_m2_por_loja_lift10"]["Joias Elegance"])
    return Fato("cenario_joias_ganho_m2", v, fmt.brl(v),
                f"{J_IN}, cenario_marco.ganho_r$_por_m2_por_loja_lift10, Joias Elegance")


# ---------------------------------------------------------------- G. o aluguel não é alavanca

@fato("corr_aluguel_sem_semestre")
def _(l):
    v = float(l.diag["motivos"][2]["corr_within_removendo_o_semestre"])
    return Fato("corr_aluguel_sem_semestre", v, fmt.ratio(v),
                f"{J_DG}, motivo do degrau de julho, corr_within_removendo_o_semestre",
                "within demeanado por loja E por semestre")


@fato("loso_baseline_mae")
def _(l):
    v = float(l.validacao["baseline_sem_sazonalidade"]["mae_pct"])
    return Fato("loso_baseline_mae", v, fmt.pct_pts(v, 1),
                f"{J_VL}, baseline_sem_sazonalidade.mae_pct (média anual da própria loja, sem sazonalidade)")


@fato("loso_ganho_pp")
def _(l):
    v = float(l.validacao["sazonal"]["ganho_sobre_baseline_pp"])
    return Fato("loso_ganho_pp", v, fmt.num(v, 1) + " p.p.",
                f"{J_VL}, sazonal.ganho_sobre_baseline_pp")


@fato("gbm_veredito")
def _(l):
    v = l.validacao["sazonal"]["veredito"]
    return Fato("gbm_veredito", v, str(v), f"{J_VL}, sazonal.veredito (mesmo protocolo LOSO)")


@fato("pca_within_preservada_var")
def _(l):
    v = float(l.pca["within_escala_preservada"]["var_explicada"][0])
    return Fato("pca_within_preservada_var", v, fmt.pct(v, 0), f"{J_PCA}, within_escala_preservada.var_explicada[0]")


@fato("pca_within_preservada_carga_aluguel")
def _(l):
    v = float(l.pca["within_escala_preservada"]["cargas_pc1"]["aluguel_m2"])
    return Fato("pca_within_preservada_carga_aluguel", v, fmt.num(v, 2),
                f"{J_PCA}, within_escala_preservada.cargas_pc1.aluguel_m2")


@fato("pca_within_preservada_carga_fluxo")
def _(l):
    v = float(l.pca["within_escala_preservada"]["cargas_pc1"]["fluxo_mil"])
    return Fato("pca_within_preservada_carga_fluxo", v, fmt.num(v, 2),
                f"{J_PCA}, within_escala_preservada.cargas_pc1.fluxo_mil")


@fato("pca_agrupado_carga_aluguel")
def _(l):
    v = float(l.pca["agrupado"]["cargas_pc1"]["aluguel_m2"])
    return Fato("pca_agrupado_carga_aluguel", v, fmt.num(v, 2), f"{J_PCA}, agrupado.cargas_pc1.aluguel_m2")


@fato("pca_agrupado_carga_fluxo")
def _(l):
    v = float(l.pca["agrupado"]["cargas_pc1"]["fluxo_mil"])
    return Fato("pca_agrupado_carga_fluxo", v, fmt.num(v, 2), f"{J_PCA}, agrupado.cargas_pc1.fluxo_mil")


# ---------------------------------------------------------------- F. receita (a definição do enunciado)

@fato("receita_shopping_ano")
def _(l):
    v = sum(r["aluguel_m2"] * l.area(r["loja"]) for r in l.fato_rows)
    return Fato("receita_shopping_ano", v, fmt.brl_compact(v),
                f"soma de aluguel_m2 × área nas 120 linhas ({F1} × {CFG}) — o que o shopping arrecada")


@fato("receita_lojas_ano")
def _(l):
    v = sum(r["vendas_m2"] * l.area(r["loja"]) for r in l.fato_rows)
    return Fato("receita_lojas_ano", v, fmt.brl_compact(v),
                f"soma de vendas_m2 × área nas 120 linhas ({F1} × {CFG}) — o que os lojistas faturam")


# ---------------------------------------------------------------- H. gráficos do slide
# O SVG é gerado das mesmas fontes que o texto, então uma coordenada também tem procedência.
# Import tardio: charts.py precisa de Livro, que é definido aqui.

@fato("grafico_sazonalidade")
def _(l):
    from .charts import indice_mensal

    return Fato("grafico_sazonalidade", None, indice_mensal(l),
                f"{F3}, indice_vendas e indice_fluxo dos 12 meses, escalados para SVG")


@fato("grafico_correlacoes")
def _(l):
    from .charts import correlacoes

    return Fato("grafico_correlacoes", None, correlacoes(l),
                f"{F1}, correlações agrupada e dentro da loja dos dois pares, escaladas para SVG")


@fato("grafico_dispersao")
def _(l):
    from .charts_dash import dispersao_lojas

    return Fato("grafico_dispersao", None, dispersao_lojas(l),
                f"{F2}, aluguel_m2_medio × vendas_m2_media × fluxo_mil_medio das 10 lojas")


@fato("grafico_projecao")
def _(l):
    from .charts_dash import projecao_mensal

    return Fato("grafico_projecao", None, projecao_mensal(l),
                f"{F3} observado contra {J_SZ} multiplicadores_mes, escalados para SVG")


@fato("grafico_cenario")
def _(l):
    from .charts_dash import cenario_barras

    return Fato("grafico_cenario", None, cenario_barras(l),
                f"{J_IN}, cenario_marco.grade — ganho em R$/m² por nível de lift")


# ---------------------------------------------------------------- I. modelo semântico do agente
# Estes tokens não são números: são o texto que o próprio agente usa para recusar. Vêm
# lidos por AST de src/agent/tools.py, nunca digitados aqui — se a ontologia mudar e o
# relatório citar a versão velha, o relatório passa a mentir sobre o sistema, calado.

@fato("agente_n_metricas")
def _(l):
    from .semantica import ORIGEM, modelo_semantico

    n = len(modelo_semantico()["METRICAS"])
    return Fato("agente_n_metricas", n, str(n), f"{ORIGEM}, len(METRICAS)")


@fato("agente_n_agregacoes")
def _(l):
    from .semantica import ORIGEM, modelo_semantico

    n = len(modelo_semantico()["AGREGACOES"])
    return Fato("agente_n_agregacoes", n, str(n), f"{ORIGEM}, len(AGREGACOES)")


@fato("agente_metricas_lista")
def _(l):
    from .semantica import ORIGEM, modelo_semantico

    m = modelo_semantico()["METRICAS"]
    texto = "\n".join(f"| `{k}` | {v} |" for k, v in m.items())
    return Fato("agente_metricas_lista", None, texto, f"{ORIGEM}, METRICAS")


@fato("agente_sem_soma_fluxo")
def _(l):
    from .semantica import ORIGEM, modelo_semantico

    return Fato("agente_sem_soma_fluxo", None,
                modelo_semantico()["_SEM_SOMA"]["fluxo_mil"],
                f"{ORIGEM}, _SEM_SOMA['fluxo_mil']")


@fato("agente_sem_soma_vendas_m2")
def _(l):
    from .semantica import ORIGEM, modelo_semantico

    return Fato("agente_sem_soma_vendas_m2", None,
                modelo_semantico()["_SEM_SOMA"]["vendas_m2"],
                f"{ORIGEM}, _SEM_SOMA['vendas_m2']")


@fato("agente_n_sem_soma")
def _(l):
    from .semantica import ORIGEM, modelo_semantico

    n = len(modelo_semantico()["_SEM_SOMA"])
    return Fato("agente_n_sem_soma", n, str(n), f"{ORIGEM}, len(_SEM_SOMA)")


# ---------------------------------------------------------------- conferências CH-4 × CH-2

def conferencias(livro: Livro) -> list[str]:
    """Recompute what CH-2 also publishes and complain when the two disagree.

    Two lanes computing the same quantity from the same data is not duplication here — it is the
    only cheap way to catch a silent format or estimator mismatch before it reaches the evaluator.
    """
    problemas: list[str] = []

    # 1. as 10 correlações por loja
    try:
        ch2 = {k: float(v) for k, v in livro.elast["corr_por_loja"].items()}
        ch4 = _corr_fluxo_por_loja(livro)
    except FonteAusente as exc:
        return [f"conferência pulada: {exc}"]

    faltando = set(ch2) ^ set(ch4)
    if faltando:
        problemas.append(f"lojas divergentes entre corr_por_loja (análise) e fato_loja_mes (fundação): {sorted(faltando)}")
    for loja in sorted(set(ch2) & set(ch4)):
        if abs(ch2[loja] - ch4[loja]) > 0.01:
            problemas.append(
                f"correlação vendas~fluxo de {loja}: análise diz {ch2[loja]:.3f}, "
                f"comunicação recomputa {ch4[loja]:.3f} sobre fato_loja_mes.csv — diferença acima de 0,01"
            )

    # 2. as seis correlações agregadas, estimador por estimador
    try:
        publicadas = livro.diag["correlacoes"]
    except FonteAusente:
        publicadas = None
    if publicadas:
        mapa = [
            ("vendas_m2~aluguel_m2", "agrupada", "corr_aluguel_pooled"),
            ("vendas_m2~aluguel_m2", "within_media_das_correlacoes_por_loja", "corr_aluguel_within_media"),
            ("vendas_m2~aluguel_m2", "within_demeanado", "corr_aluguel_within_demean"),
            ("vendas_m2~fluxo_mil", "agrupada", "corr_fluxo_pooled"),
            ("vendas_m2~fluxo_mil", "within_media_das_correlacoes_por_loja", "corr_fluxo_within_media"),
            ("vendas_m2~fluxo_mil", "within_demeanado", "corr_fluxo_within_demean"),
        ]
        for par, chave, token in mapa:
            esperado = float(publicadas[par][chave])
            obtido = livro.get(token).valor
            if abs(esperado - obtido) > 0.001:
                problemas.append(
                    f"{par} [{chave}]: análise diz {esperado:.4f}, comunicação recomputa {obtido:.4f}"
                )

    # 3. o cenário de março, recomputado da elasticidade
    try:
        grade = livro.insights["cenario_marco"]["grade"]
        elast = livro.get("elasticidade").valor
        base = livro.get("marco_vendas_m2").valor
        for linha in grade:
            lift = float(linha["lift_fluxo_pct"]) / 100
            recomputado = ((1 + lift) ** elast - 1) * 100
            if abs(recomputado - float(linha["ganho_vendas_pct"])) > 0.1:
                problemas.append(
                    f"cenário lift {linha['lift_fluxo_pct']}%: análise diz +{linha['ganho_vendas_pct']}% de vendas, "
                    f"comunicação recomputa +{recomputado:.2f}% aplicando a elasticidade publicada"
                )
            ganho = base * ((1 + lift) ** elast - 1)
            if abs(ganho - float(linha["ganho_r$_por_m2"])) > 1.0:
                problemas.append(
                    f"cenário lift {linha['lift_fluxo_pct']}%: análise diz R$ {linha['ganho_r$_por_m2']}/m², "
                    f"comunicação recomputa R$ {ganho:.2f}/m² sobre a base de março"
                )
    except (FonteAusente, KeyError, ValueError) as exc:
        problemas.append(f"cenário não conferido: {exc}")

    return problemas
