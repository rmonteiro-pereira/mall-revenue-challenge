"""Canonical paths for the CH-2 lane."""

from pathlib import Path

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

MODEL_CARD_MD = DOCS / "model_card.md"
ANALISE_MD = DOCS / "CH2-ANALISE.md"
