"""CH-1 foundation pipeline: ingest -> validate -> clean -> features -> tidy CSVs.

Este __init__ é também a configuração — paths, vocabulário canônico e schemas
de saída (ex-config.py): é a forma executável de docs/CONTRATO.md, e a única
fonte para qualquer coisa sobre a qual outra lane poderia discordar. A cadeia
em si mora em __main__.py; o gerador do substituto, em generate_synthetic.py;
o registro de procedência, em provenance.py.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

RAW_DIR = ROOT / "data" / "raw"
SYNTHETIC_DIR = ROOT / "data" / "synthetic"

# Overridable so the notebook can be run against a synthetic build without
# swapping the files under data/processed/ - three other lanes read those live,
# and handing them synthetic numbers for a few seconds is a silent failure.
PROCESSED_DIR = Path(os.environ.get("MALL_PROCESSED_DIR", ROOT / "data" / "processed"))
REPORTS_DIR = ROOT / "reports"

RAW_FILE = RAW_DIR / "base_shopping.csv"
# Deliberately NOT under data/raw/: that whole directory is gitignored as
# employer data, and the synthetic file is the one thing that must ship so the
# public repo runs end to end.
SYNTHETIC_FILE = SYNTHETIC_DIR / "base_shopping_synthetic.csv"

# --- raw file dialect -------------------------------------------------------
# Employer file: ';' separated, UTF-8 with BOM, '.' as decimal separator.
RAW_SEP = ";"
RAW_ENCODING = "utf-8-sig"

# --- processed file dialect -------------------------------------------------
# Contract: CSV UTF-8, ',' separator, '.' decimal, always a header row.
# No BOM: CH-2/CH-3 read these with pandas defaults and a BOM would leak into
# the first column name. Power BI needs an explicit encoding/locale instead -
# see docs/POWERBI-IMPORT.md.
OUT_SEP = ","
OUT_ENCODING = "utf-8"
OUT_LINE_TERMINATOR = "\n"

# --- canonical vocabulary ---------------------------------------------------
MONTHS: tuple[str, ...] = (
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
)
MONTH_TO_NUM: dict[str, int] = {name: i for i, name in enumerate(MONTHS, start=1)}

STORES: tuple[str, ...] = (
    "Beleza Pura",
    "Brinquedo Mania",
    "Calçados Prime",
    "Casa & Estilo",
    "Esporte Total",
    "Joias Elegance",
    "Livraria Horizonte",
    "Moda Viva",
    "Sabor Gourmet",
    "Tech Center",
)

# evento is a deterministic function of the month (12 events, 12 months).
# Kept here so the synthetic generator reproduces the same confounding.
MONTH_TO_EVENT: dict[str, str] = {
    "Janeiro": "Férias de verão",
    "Fevereiro": "Carnaval",
    "Março": "Sem evento especial",
    "Abril": "Páscoa",
    "Maio": "Dia das Mães",
    "Junho": "Dia dos Namorados / Festas Juninas",
    "Julho": "Desconto de inverno",
    "Agosto": "Dia dos Pais",
    "Setembro": "Setembro de compras",
    "Outubro": "Dia das Crianças",
    "Novembro": "Black Friday",
    "Dezembro": "Natal",
}

N_STORES = len(STORES)
N_MONTHS = len(MONTHS)
N_ROWS = N_STORES * N_MONTHS  # 120

# --- raw -> internal column names ------------------------------------------
RAW_COLUMNS: dict[str, str] = {
    "Mês": "mes_nome",
    "Nome da Loja": "loja",
    "Vendas/m² (R$)": "vendas_m2",
    "Aluguel/m² (R$)": "aluguel_m2",
    "Fluxo de Visitantes (mil)": "fluxo_mil",
    "Evento/Feriado": "evento",
}

MEASURES: tuple[str, ...] = ("vendas_m2", "aluguel_m2", "fluxo_mil")

# --- output schemas (column order is part of the contract) ------------------
SCHEMA_FATO: tuple[str, ...] = (
    "loja",
    "mes_num",
    "mes_nome",
    "evento",
    "vendas_m2",
    "aluguel_m2",
    "fluxo_mil",
)
SCHEMA_DIM_LOJA: tuple[str, ...] = (
    "loja",
    "aluguel_m2_medio",
    "vendas_m2_media",
    "fluxo_mil_medio",
    "aluguel_pct_vendas",
)
SCHEMA_SERIE_MENSAL: tuple[str, ...] = (
    "mes_num",
    "mes_nome",
    "evento",
    "vendas_m2_media",
    "fluxo_mil_medio",
    "vendas_por_visitante",
    "indice_vendas",
    "indice_fluxo",
)

# Decimals for derived columns. Raw measures are written as they arrive.
ROUND_DERIVED = 4
