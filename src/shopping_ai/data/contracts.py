"""Canonical tabular and pipeline result contracts."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

MONTH_NAMES = (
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
MONTH_TO_NUMBER = {name: number for number, name in enumerate(MONTH_NAMES, 1)}

RAW_COLUMNS = {
    "Mês": "month_name",
    "Nome da Loja": "store_name",
    "Vendas/m² (R$)": "sales_per_sqm",
    "Aluguel/m² (R$)": "rent_per_sqm",
    "Fluxo de Visitantes (mil)": "visitor_flow_thousands",
    "Evento/Feriado": "event_name",
}

SILVER_COLUMNS = (
    "month_number",
    "month_name",
    "store_id",
    "store_name",
    "sales_per_sqm",
    "rent_per_sqm",
    "visitor_flow_thousands",
    "event_name",
)


class QualityCheck(BaseModel):
    name: str
    severity: Literal["critical", "warning"]
    passed: bool
    detail: str = ""
    failed_rows: list[int] = Field(default_factory=list)


class QualityReport(BaseModel):
    pipeline_run_id: str
    dataset_hash: str
    created_at: datetime
    checks: list[QualityCheck]

    @property
    def critical_failures(self) -> list[QualityCheck]:
        return [check for check in self.checks if check.severity == "critical" and not check.passed]

    @property
    def warnings(self) -> list[QualityCheck]:
        return [check for check in self.checks if check.severity == "warning" and not check.passed]


class PipelineResult(BaseModel):
    pipeline_run_id: str
    dataset_hash: str
    source_file: Path
    bronze_file: Path
    silver_file: Path
    gold_files: list[Path]
    quality_report: Path
    warnings: int = 0
