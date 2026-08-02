"""Canonical paths for the CH-2 lane."""

import os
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
