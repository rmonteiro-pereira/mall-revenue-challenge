"""Data loading and canonical paths for the analysis lane (CH-2).

The final code reads `data/processed/` as specified in docs/CONTRATO.md. While
CH-1 has not delivered, `load_fato()` falls back to deriving the exact same
schema from `data/raw/base_shopping.csv` so this lane is never blocked. The
fallback is a prototype path, not a second source of truth: when the processed
file appears it wins, and `load_fato()` reports which source it used.
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

# --- caminhos canônicos da lane (ex-paths.py; um conceito, um arquivo) ------
ROOT = Path(__file__).resolve().parents[2]

DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"
DOCS = ROOT / "docs"

RAW_CSV = DATA_RAW / "base_shopping.csv"
FATO_LOJA_MES = DATA_PROCESSED / "fato_loja_mes.csv"
DIM_LOJA = DATA_PROCESSED / "dim_loja.csv"
SERIE_MENSAL = DATA_PROCESSED / "serie_mensal.csv"

PCA_JSON = REPORTS / "pca.json"
MODELO_SAZONAL_JSON = REPORTS / "modelo_sazonal.json"
MODELO_ELASTICIDADE_JSON = REPORTS / "modelo_elasticidade.json"
MODEL_CARD_JSON = REPORTS / "model_card.json"
DIAGNOSTICO_ALUGUEL_JSON = REPORTS / "diagnostico_aluguel.json"
INSIGHTS_JSON = REPORTS / "insights.json"
VALIDACAO_JSON = REPORTS / "validacao.json"
DIAGNOSTICOS_JSON = REPORTS / "diagnosticos.json"
SHAP_JSON = REPORTS / "shap.json"

MODEL_CARD_MD = DOCS / "model_card.md"
ANALISE_MD = DOCS / "CH2-ANALISE.md"

# Onde cai o render sobre o dado do EMPREGADOR (decisão em CONTRATO-ISSUES #21):
# a versão versionada de docs/model_card.md e docs/CH2-ANALISE.md é SEMPRE a
# sintética — a única que qualquer clone reproduz — e o CI compara o render do
# clone limpo com o commitado. O render real nunca toca docs/: vai para a pasta
# de entrega, fora do controle de versão (entrega/ está no .gitignore;
# OFL_DIR_ENTREGA aponta para a pasta de entrega privada quando ela mora fora
# do repositório).
DIR_ENTREGA = Path(os.getenv("OFL_DIR_ENTREGA") or (ROOT / "entrega"))

MESES = [
    "Janeiro",
    "Fevereiro",
    "Março",
    "Abril",
    "Maio",
    "Junho",
    "Julho",
    "Agosto",
    "Setembro",
    "Outubro",
    "Novembro",
    "Dezembro",
]
MES_NUM = {nome: i + 1 for i, nome in enumerate(MESES)}

FATO_COLUNAS = [
    "loja",
    "mes_num",
    "mes_nome",
    "evento",
    "vendas_m2",
    "aluguel_m2",
    "fluxo_mil",
]

NUMERICAS = ["vendas_m2", "aluguel_m2", "fluxo_mil"]

# Raw column headers, in the employer's original spelling.
_RAW_RENAME = {
    "Mês": "mes_nome",
    "Nome da Loja": "loja",
    "Vendas/m² (R$)": "vendas_m2",
    "Aluguel/m² (R$)": "aluguel_m2",
    "Fluxo de Visitantes (mil)": "fluxo_mil",
    "Evento/Feriado": "evento",
}


def _read_raw() -> pd.DataFrame:
    """Derive the fato_loja_mes schema straight from the employer's CSV."""
    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            df = pd.read_csv(RAW_CSV, sep=";", decimal=".", encoding=encoding)
            break
        except UnicodeDecodeError as exc:  # pragma: no cover - encoding probe
            last_error = exc
    else:  # pragma: no cover - encoding probe
        raise RuntimeError(f"não consegui decodificar {RAW_CSV}") from last_error

    missing = set(_RAW_RENAME) - set(df.columns)
    if missing:
        raise ValueError(f"colunas ausentes no CSV bruto: {sorted(missing)}")

    df = df.rename(columns=_RAW_RENAME)
    df["mes_num"] = df["mes_nome"].map(MES_NUM)
    if df["mes_num"].isna().any():
        desconhecidos = sorted(df.loc[df["mes_num"].isna(), "mes_nome"].unique())
        raise ValueError(f"nomes de mês não reconhecidos: {desconhecidos}")
    df["mes_num"] = df["mes_num"].astype(int)
    return df[FATO_COLUNAS]


def load_fato() -> tuple[pd.DataFrame, str]:
    """Return (fato_loja_mes, fonte).

    `fonte` is either "data/processed/fato_loja_mes.csv" (CH-1 delivered) or
    "data/raw/base_shopping.csv (fallback)". Everything downstream records this
    string so no output can be mistaken about where its numbers came from.
    """
    if FATO_LOJA_MES.exists():
        df = pd.read_csv(FATO_LOJA_MES, sep=",", decimal=".", encoding="utf-8")
        fonte = "data/processed/fato_loja_mes.csv"
        missing = set(FATO_COLUNAS) - set(df.columns)
        if missing:
            raise ValueError(
                f"{FATO_LOJA_MES.name} não cumpre o contrato, faltam: {sorted(missing)}"
            )
        df = df[FATO_COLUNAS]
    else:
        df = _read_raw()
        fonte = "data/raw/base_shopping.csv (fallback, fundação ainda não entregou)"

    df = df.sort_values(["loja", "mes_num"]).reset_index(drop=True)
    validar_fato(df)
    return df, fonte


def validar_fato(df: pd.DataFrame) -> None:
    """Fail loudly rather than model a table that broke the contract."""
    problemas = []
    if len(df) != 120:
        problemas.append(f"esperava 120 linhas, encontrei {len(df)}")
    if df["loja"].nunique() != 10:
        problemas.append(f"esperava 10 lojas, encontrei {df['loja'].nunique()}")
    if sorted(df["mes_num"].unique()) != list(range(1, 13)):
        problemas.append("mes_num não cobre 1..12")
    if df[NUMERICAS].isna().any().any():
        problemas.append("há nulos nas colunas numéricas")
    if df.duplicated(["loja", "mes_num"]).any():
        problemas.append("há pares (loja, mes) duplicados")
    if (df[NUMERICAS] <= 0).any().any():
        problemas.append("há valores não positivos — log() quebraria")
    if problemas:
        raise ValueError("fato_loja_mes inválido: " + "; ".join(problemas))


def com_logs(df: pd.DataFrame) -> pd.DataFrame:
    """Add the log columns every model in this lane is specified on."""
    out = df.copy()
    out["log_vendas"] = np.log(out["vendas_m2"])
    out["log_fluxo"] = np.log(out["fluxo_mil"])
    out["log_aluguel"] = np.log(out["aluguel_m2"])
    return out


def demean_por_loja(df: pd.DataFrame, colunas: list[str]) -> pd.DataFrame:
    """Within transform: subtract each store's own mean from each column.

    This is the "compare each store with itself" operation that the whole lane
    rests on — the within PCA and the within correlations both use it.
    """
    out = df.copy()
    out[colunas] = out.groupby("loja")[colunas].transform(lambda s: s - s.mean())
    return out
