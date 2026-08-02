"""Check the CH-2 outputs against docs/CONTRATO.md — facts and schema.

    python -m src.analysis.verify

Two things are checked, and a failure in either exits non-zero:

1. **Facts.** Every measured fact in the contract that this lane rests on, and
   every value this lane's mandate predicted, re-derived from
   `data/processed/fato_loja_mes.csv` and compared to the contract's number.
2. **Schema.** Every key the contract promises for `pca.json`,
   `modelo_sazonal.json`, `modelo_elasticidade.json` and `model_card.json` is
   present in the file actually on disk.

Run it after `python -m src.analysis.run_all`. A divergence is a finding, not a typo:
it means the data moved under the analysis, and it should be reported rather
than silently absorbed.
"""

from __future__ import annotations

import json
import sys

import numpy as np

from . import paths
from .io import NUMERICAS, com_logs, demean_por_loja, load_fato
from .proveniencia import e_sintetico, resolver as resolver_proveniencia

TOL = 0.0006  # contract facts are quoted to 3-4 decimals


class Checador:
    """Rows are tagged 'num' or 'cond', and the difference matters.

    The contract's measured facts were taken on the employer's base. A run over
    CH-1's synthetic stand-in reproduces the *structure* — 120 rows, 10 stores,
    event identical to month — but not the *values*: the numbers land close, not
    equal. So on a synthetic run a numeric divergence is the expected outcome and
    must not be reported as a failure, while a structural one still is.
    """

    def __init__(self) -> None:
        self.linhas: list[tuple[str, str, str, bool, str]] = []

    def num(self, nome: str, obtido: float, esperado: float, tol: float = TOL) -> None:
        ok = abs(float(obtido) - float(esperado)) <= tol
        self.linhas.append((nome, f"{obtido:.4f}", f"{esperado:.4f}", ok, "num"))

    def cond(self, nome: str, ok: bool, obtido: str = "", esperado: str = "") -> None:
        self.linhas.append((nome, obtido, esperado, bool(ok), "cond"))

    def falhas(self, sintetico: bool = False) -> int:
        return sum(
            1
            for *_, ok, tipo in self.linhas
            if not ok and not (sintetico and tipo == "num")
        )

    def divergencias_numericas(self) -> int:
        return sum(1 for *_, ok, tipo in self.linhas if not ok and tipo == "num")

    def imprimir(self, titulo: str, sintetico: bool = False) -> None:
        print(f"\n{titulo}")
        largura = max(len(n) for n, *_ in self.linhas)
        for nome, obtido, esperado, ok, tipo in self.linhas:
            if ok:
                marca = "ok   "
            elif sintetico and tipo == "num":
                marca = "dif  "  # expected on synthetic, not a failure
            else:
                marca = "FALHA"
            extra = f"  obtido {obtido}  esperado {esperado}" if obtido else ""
            print(f"  {marca} {nome.ljust(largura)}{extra}")


def checar_fatos(df) -> Checador:
    c = Checador()
    d = com_logs(df)

    c.cond("120 linhas", len(df) == 120, str(len(df)), "120")
    c.cond("10 lojas", df["loja"].nunique() == 10, str(df["loja"].nunique()), "10")
    c.cond("0 nulos", int(df.isna().sum().sum()) == 0)
    c.cond("0 duplicatas", not df.duplicated(["loja", "mes_num"]).any())

    pares = df[["mes_num", "evento"]].drop_duplicates()
    c.cond("evento identico a mes (12 pares)", len(pares) == 12, str(len(pares)), "12")

    g = df.groupby("loja")["aluguel_m2"]
    c.num("aluguel sigma entre lojas", g.mean().std(ddof=1), 26.57, 0.006)
    c.num("aluguel sigma dentro da loja", g.std(ddof=1).mean(), 2.67, 0.006)

    idx = df.groupby("mes_num")["aluguel_m2"].mean()
    idx = idx / idx.mean()
    c.num("aluguel indice H1", idx.loc[1:6].mean(), 0.9831)
    c.num("aluguel indice H2", idx.loc[7:12].mean(), 1.0169)
    c.num("degrau de julho %", (idx.loc[7:12].mean() / idx.loc[1:6].mean() - 1) * 100, 3.43, 0.006)

    pct = df.groupby("loja")["aluguel_m2"].sum() / df.groupby("loja")["vendas_m2"].sum() * 100
    c.num("aluguel % vendas minimo (Joias)", pct.min(), 7.25, 0.006)
    c.num("aluguel % vendas maximo (Livraria)", pct.max(), 10.10, 0.006)

    c.num("corr agrupada vendas~aluguel", df["vendas_m2"].corr(df["aluguel_m2"]), 0.856, 0.0006)
    c.num("corr agrupada vendas~fluxo", df["vendas_m2"].corr(df["fluxo_mil"]), 0.506, 0.0006)

    por_loja_al = df.groupby("loja").apply(
        lambda x: x["vendas_m2"].corr(x["aluguel_m2"]), include_groups=False
    ).mean()
    por_loja_fl = df.groupby("loja").apply(
        lambda x: x["vendas_m2"].corr(x["fluxo_mil"]), include_groups=False
    ).mean()
    dm = demean_por_loja(df, list(NUMERICAS))
    c.num("corr within (media por loja) vendas~aluguel", por_loja_al, 0.533, 0.0006)
    c.num("corr within (demeanado) vendas~aluguel", dm["vendas_m2"].corr(dm["aluguel_m2"]), 0.543, 0.0006)
    c.num("corr within (media por loja) vendas~fluxo", por_loja_fl, 0.945, 0.0006)
    c.num("corr within (demeanado) vendas~fluxo", dm["vendas_m2"].corr(dm["fluxo_mil"]), 0.907, 0.0006)

    piv = df.pivot(index="mes_num", columns="loja", values="fluxo_mil")
    fora = piv.corr().to_numpy()[np.triu_indices(10, k=1)]
    c.num("fluxo corr minima entre lojas", fora.min(), 0.876, 0.0006)
    c.num("fluxo corr mediana entre lojas", np.median(fora), 0.933, 0.0006)

    mensal = df.groupby("mes_num").agg(v=("vendas_m2", "mean"), f=("fluxo_mil", "mean"))
    iv = mensal["v"] / mensal["v"].mean()
    if_ = mensal["f"] / mensal["f"].mean()
    c.num("Marco vendas vs media %", (iv.loc[3] - 1) * 100, -17.1, 0.06)
    c.num("Marco fluxo vs media %", (if_.loc[3] - 1) * 100, -20.7, 0.06)
    c.num("Dezembro vendas vs media %", (iv.loc[12] - 1) * 100, 34.9, 0.06)
    c.num("Novembro vendas vs media %", (iv.loc[11] - 1) * 100, 22.5, 0.06)

    # Sales per visitor: mean of per-store ratios (CONTRATO-ISSUES #4 / #12).
    d["vpv"] = d["vendas_m2"] / d["fluxo_mil"]
    vpv = d.groupby("mes_num")["vpv"].mean()
    vpv = vpv / vpv.mean()
    for mes, esperado in [(9, 1.063), (3, 1.043), (11, 0.970), (12, 0.962), (1, 0.892)]:
        c.num(f"vendas/visitante indice mes {mes:02d}", vpv.loc[mes], esperado, 0.0006)

    return c


def checar_schema() -> Checador:
    c = Checador()

    exigido = {
        paths.PCA_JSON: ["agrupado", "within"],
        paths.MODELO_SAZONAL_JSON: [
            "tipo", "r2_in_sample", "efeitos_loja", "multiplicadores_mes",
            "residuo_sigma", "validacao", "nao_validavel",
        ],
        paths.MODELO_ELASTICIDADE_JSON: [
            "tipo", "elasticidade", "ic95", "r2", "corr_por_loja", "aviso",
        ],
        paths.MODEL_CARD_JSON: [
            "pode_afirmar", "nao_pode_afirmar", "dados_que_eu_pediria",
        ],
        paths.DIAGNOSTICOS_JSON: [
            "regime_amostral", "multicolinearidade", "heterocedasticidade",
            "autocorrelacao", "normalidade", "influencia", "pca",
            "especificacao_funcional", "o_que_muda_nas_conclusoes",
        ],
        paths.SHAP_JSON: [
            "decomposicao_analitica_do_linear", "interacao_no_gbm_shapley",
            "interacao_por_ablacao_de_profundidade", "estabilidade",
            "potencia_dos_detectores", "veredito_sobre_a_frase_publicada",
            "onde_shap_e_ornamental", "dependencia_shap", "o_que_enfraquece",
        ],
    }

    for caminho, chaves in exigido.items():
        nome = caminho.name
        if not caminho.exists():
            c.cond(f"{nome} existe", False, "ausente", "rode run_all")
            continue
        c.cond(f"{nome} existe", True)
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        for chave in chaves:
            c.cond(f"{nome}:{chave}", chave in dados)

    if paths.PCA_JSON.exists():
        pca = json.loads(paths.PCA_JSON.read_text(encoding="utf-8"))
        for bloco in ("agrupado", "within"):
            if bloco in pca:
                for chave in ("var_explicada", "cargas_pc1", "interpretacao"):
                    c.cond(f"pca.json:{bloco}.{chave}", chave in pca[bloco])
        # The values the mandate predicted for the two PCAs.
        if "agrupado" in pca:
            c.num("pca agrupado PC1 var", pca["agrupado"]["var_explicada"][0], 0.71, 0.006)
            for col, esperado in [("vendas_m2", 0.66), ("aluguel_m2", 0.61), ("fluxo_mil", 0.44)]:
                c.num(f"pca agrupado carga {col}", pca["agrupado"]["cargas_pc1"][col], esperado, 0.006)
        if "within" in pca:
            c.num("pca within PC1 var", pca["within"]["var_explicada"][0], 0.77, 0.006)

    # Every artifact must carry provenance, and all of them must agree — a
    # report built from two different runs is worse than one with no label.
    blocos = {}
    for caminho in exigido:
        if caminho.exists():
            dados = json.loads(caminho.read_text(encoding="utf-8"))
            proc = dados.get("fonte_dos_dados")
            c.cond(f"{caminho.name}: proveniência presente", isinstance(proc, dict))
            if isinstance(proc, dict):
                blocos[caminho.name] = (
                    proc.get("rotulo"),
                    proc.get("hash_tabela_analitica"),
                )
    if blocos:
        distintos = set(blocos.values())
        c.cond(
            "todos os artefatos vêm da mesma execução",
            len(distintos) == 1,
            f"{len(distintos)} combinação(ões) rótulo+hash",
            "1",
        )

    # The diagnostics are structural, not numeric: the VIF of log(fluxo) has to
    # cross the cut-off between the two specifications on ANY base where the
    # `por_que_nao_empilhar` claim is true. Checked as `cond`, so a synthetic run
    # is held to it too — a value check would be waived there and this is exactly
    # the claim that must not be waived.
    if paths.DIAGNOSTICOS_JSON.exists():
        d = json.loads(paths.DIAGNOSTICOS_JSON.read_text(encoding="utf-8"))
        m = d["multicolinearidade"]
        c.cond(
            "VIF do fluxo abaixo do corte sem FE de mes",
            m["vif_log_fluxo_sem_fe_mes"] < m["corte_vif"],
            f"{m['vif_log_fluxo_sem_fe_mes']:.2f}",
            f"< {m['corte_vif']:.0f}",
        )
        c.cond(
            "VIF do fluxo acima do corte com FE de mes",
            m["vif_log_fluxo_com_fe_mes"] > m["corte_vif"],
            f"{m['vif_log_fluxo_com_fe_mes']:.2f}",
            f"> {m['corte_vif']:.0f}",
        )
        c.cond(
            "balanco de conclusoes foi calculado",
            bool(d["o_que_muda_nas_conclusoes"]["fortalecidas"]),
        )

    # SHAP: só as afirmações que valem em QUALQUER base entram aqui, e entram como
    # `cond` — um `num` seria dispensado na execução sintética, e estas são
    # exatamente as que não podem ser dispensadas. A identidade
    # média|φ| = |β|·E|x − x̄| e a acurácia local são propriedades da álgebra, não
    # do dado; o share de interação de um modelo LINEAR é zero por construção; e
    # um detector que decide o veredito tem de trazer sua potência declarada.
    if paths.SHAP_JSON.exists():
        s = json.loads(paths.SHAP_JSON.read_text(encoding="utf-8"))
        cond = s["decomposicao_analitica_do_linear"]["condicional_elasticidade"]
        ident = cond["identidade_com_a_tabela_de_coeficientes"]["log_fluxo"]
        c.cond(
            "SHAP do linear == coeficiente x dispersao",
            ident["diferenca"] < 1e-9,
            f"{ident['diferenca']:.2e}",
            "< 1e-9",
        )
        c.cond(
            "acuracia local do linear (f = E[f] + soma phi)",
            cond["erro_maximo_de_aditividade"] < 1e-9,
            f"{cond['erro_maximo_de_aditividade']:.2e}",
            "< 1e-9",
        )
        controle = s["interacao_no_gbm_shapley"]["controle_do_estimador_modelo_linear"]
        c.cond(
            "estimador de interacao devolve 0 num modelo linear",
            controle["share_interacao"] < 1e-9,
            f"{controle['share_interacao']:.2e}",
            "< 1e-9",
        )
        veredito = s["veredito_sobre_a_frase_publicada"]
        c.cond(
            "todo detector do veredito declara potencia",
            all("potencia_demonstrada" in d for d in veredito["detectores"].values()),
        )
        c.cond(
            "so detector com potencia derruba a frase",
            all(
                veredito["detectores"][n]["potencia_demonstrada"]
                for n in veredito["detectores_que_acusaram"]
            ),
        )
        c.cond(
            "algum detector tem potencia demonstrada",
            bool(s["potencia_dos_detectores"]["com_potencia_demonstrada"]),
        )

    if paths.MODELO_SAZONAL_JSON.exists():
        m = json.loads(paths.MODELO_SAZONAL_JSON.read_text(encoding="utf-8"))
        c.num("R2 sazonal", m["r2_in_sample"], 0.963, 0.0006)

    if paths.MODELO_ELASTICIDADE_JSON.exists():
        m = json.loads(paths.MODELO_ELASTICIDADE_JSON.read_text(encoding="utf-8"))
        c.num("elasticidade", m["elasticidade"], 0.93, 0.006)
        c.num("R2 condicional", m["r2"], 0.967, 0.0006)
        c.num("elasticidade com FE de mes (nao usar)", m["elasticidade_com_fe_mes"], 1.36, 0.006)
        c.cond(
            "elasticidade < 1 (nao inflada)",
            m["elasticidade"] < 1.0,
            f"{m['elasticidade']:.4f}",
            "< 1.0",
        )

    return c


def main() -> int:
    df, fonte = load_fato()
    proc = resolver_proveniencia(fonte, n_linhas=len(df))
    sintetico = e_sintetico(proc)

    print(f"arquivo lido:  {proc['arquivo_lido']}")
    print(f"proveniência:  {proc['rotulo']} — {proc['descricao']}")
    if "problema" in proc:
        print(f"  ATENÇÃO: {proc['problema']}")
    if sintetico:
        print(
            "  Os 'fatos medidos' do contrato foram tomados sobre a base do "
            "empregador. Nesta execução sintética, divergência de VALOR é "
            "esperada e aparece como 'dif'; só divergência de ESTRUTURA falha."
        )

    fatos = checar_fatos(df)
    fatos.imprimir("fatos medidos do contrato", sintetico)

    schema = checar_schema()
    schema.imprimir("schema e valores dos JSONs em reports/", sintetico)

    total = len(fatos.linhas) + len(schema.linhas)
    falhas = fatos.falhas(sintetico) + schema.falhas(sintetico)
    difs = fatos.divergencias_numericas() + schema.divergencias_numericas()

    print(f"\n{total - falhas - (difs if sintetico else 0)}/{total} verificações passaram")
    if sintetico and difs:
        print(
            f"{difs} valor(es) diferem dos fatos do contrato — esperado sobre o "
            "substituto sintético, ver docs/_processo/PROVENIENCIA-PENDENTE.md"
        )
    if falhas:
        print(
            f"{falhas} FALHA(S). Divergência é achado, não erro de digitação — "
            "registre em docs/_processo/CONTRATO-ISSUES.md antes de ajustar número."
        )
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
