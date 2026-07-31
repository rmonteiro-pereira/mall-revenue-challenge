"""Loading of the files CH-4 is allowed to read, and nothing else.

CH-4 reads CH-1's tidy CSVs, CH-2's model JSONs and its own assumption file. It never reads
data/raw/ — that is employer data, and a communication lane has no business touching it.

A missing upstream file is reported as "this lane owes this file", not as a stack trace, because
while the lanes run in parallel a missing file is the normal state, not a bug.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Source:
    path: str
    lane: str
    descricao: str


SOURCES: dict[str, Source] = {
    "fato": Source("data/processed/fato_loja_mes.csv", "CH-1", "tabela analítica base, 120 linhas"),
    "dim": Source("data/processed/dim_loja.csv", "CH-1", "atributos por loja"),
    "serie": Source("data/processed/serie_mensal.csv", "CH-1", "agregado mensal do shopping"),
    "sazonal": Source("reports/modelo_sazonal.json", "CH-2", "modelo incondicional (projeção)"),
    "elasticidade": Source("reports/modelo_elasticidade.json", "CH-2", "modelo condicional (cenário)"),
    "pca": Source("reports/pca.json", "CH-2", "PCA agrupado e within"),
    "model_card": Source("reports/model_card.json", "CH-2", "o que não se pode afirmar"),
    "insights": Source("reports/insights.json", "CH-2", "achados e o cenário de março"),
    "validacao": Source("reports/validacao.json", "CH-2", "LOSO, baseline e comparação com GBM"),
    "diag_aluguel": Source("reports/diagnostico_aluguel.json", "CH-2", "por que o aluguel não é alavanca"),
    "areas": Source("config/store_areas.json", "CH-4", "premissa de área (ABL) por loja"),
}


class FonteAusente(Exception):
    """An upstream file the deliverable needs does not exist yet."""

    def __init__(self, key: str):
        src = SOURCES[key]
        self.key = key
        self.source = src
        super().__init__(
            f"falta {src.path} (dono: {src.lane} — {src.descricao}). "
            f"Enquanto a lane {src.lane} não entregar esse arquivo, todo número que depende dele "
            f"fica sem fonte, e sem fonte o número não existe."
        )


def _coerce(value: str):
    """CSV cells arrive as text. Numbers become floats; everything else stays text."""
    text = (value or "").strip()
    if text == "":
        return None
    try:
        return float(text)
    except ValueError:
        return text


def read_csv(key: str) -> list[dict]:
    """Contract format: UTF-8, ',' separator, '.' decimal, always with a header."""
    path = REPO_ROOT / SOURCES[key].path
    if not path.exists():
        raise FonteAusente(key)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = [{k: _coerce(v) for k, v in row.items()} for row in csv.DictReader(handle)]
    if not rows:
        raise ValueError(f"{SOURCES[key].path} existe mas está vazio")
    return rows


def read_json(key: str) -> dict:
    path = REPO_ROOT / SOURCES[key].path
    if not path.exists():
        raise FonteAusente(key)
    return json.loads(path.read_text(encoding="utf-8"))


def status() -> list[tuple[str, Source, bool]]:
    """Which upstream files exist right now — used by `python -m src.ch4 status`."""
    return [
        (key, src, (REPO_ROOT / src.path).exists())
        for key, src in SOURCES.items()
    ]
