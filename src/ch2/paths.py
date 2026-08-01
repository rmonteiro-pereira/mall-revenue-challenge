"""Canonical paths for the CH-2 lane."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"
DOCS = ROOT / "docs"

# Renderizações feitas sobre a base do empregador. Fora do git, junto com o
# RELATORIO.pdf e o slide.pdf da entrega privada.
#
# Existe porque `docs/` guarda documentos gerados que são versionados, e o
# conteúdo deles depende da base que os gerou: quem tem `data/raw/` renderiza
# "empregador", um clone limpo renderiza "sintetico". Sem separar os destinos, o
# arquivo versionado oscila conforme quem rodou por último — foi assim que a
# `main` congelou um banner obsoleto dizendo que `_fonte.json` não existia.
# Ver docs/CONTRATO-ISSUES.md #21.
ENTREGA_PRIVADA = ROOT / "entrega-privada"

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
