"""Support data for the panels Power BI cannot compute on its own.

The web dashboard asks the API for the next-month forecast and for the flow scenario. Power BI has
no model at refresh time, and writing the coefficients into DAX would create a second copy of the
model that ages on its own. So the same ``PredictionService`` the API uses is asked here, offline,
and what lands in ``powerbi/dados_apoio/`` is only its answers.

The grid is pre-computed rather than parameterised because a slicer cannot call a model: every
(store, month, flow variation) the panel can show is a row that already exists.

The PCA diagnostics ride along for the same reason: KMO and Bartlett live in
``artifacts/pca/pca_config.json``, and typing them into a DAX measure would be a second copy.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from shopping_ai.modeling.service import PredictionRequest, PredictionService
from shopping_ai.settings import Settings, load_settings

SUPPORT_DIRECTORY = "dados_apoio"
FORECAST_FILE = "previsao_proximo_mes.csv"
SCENARIO_FILE = "cenario_fluxo.csv"
PCA_FILE = "pca_diagnosticos.csv"

#: The web slider runs from -20% to +30%. A slicer holds discrete values, and the conditional
#: nowcast is linear in flow, so five-point steps describe the same line with eleven rows.
FLOW_VARIATIONS = tuple(range(-20, 31, 5))

#: What the dashboard asks for when it projects the month after the last observed one.
FORECAST_EVENT = "Sem evento especial"


def _target_directory(settings: Settings) -> Path:
    directory = settings.root / "powerbi" / SUPPORT_DIRECTORY
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _forecast(service: PredictionService, history: pd.DataFrame) -> pd.DataFrame:
    """One row per store: the month after the last observed one, flow and rent held.

    Mirrors ``Dashboard.prediction`` in ``apps/web``: the baseline is each store's latest row and
    the horizon is a single month, so the KPI in Power BI and the KPI in the browser are the same
    number produced by the same code.
    """
    latest_month = int(history["month_number"].max())
    target_month = latest_month % 12 + 1
    rows = []
    for store_id, frame in history.groupby("store_id", sort=True):
        baseline = frame.sort_values("month_number").iloc[-1]
        result = service.predict(
            PredictionRequest(
                store_id=str(store_id),
                month_number=target_month,
                rent_per_sqm=float(baseline["rent_per_sqm"]),
                event_name=FORECAST_EVENT,
                forecast_horizon=1,
            )
        )
        rows.append(
            {
                "store_id": store_id,
                "store_name": baseline["store_name"],
                "mes_alvo": target_month,
                "valor": round(result.value, 2),
                "ic_baixo": round(result.prediction_interval[0], 2),
                "ic_alto": round(result.prediction_interval[1], 2),
                "fora_do_dominio": int(result.out_of_distribution),
                "model_version": result.model_version,
            }
        )
    return pd.DataFrame(rows)


def _scenarios(service: PredictionService, history: pd.DataFrame) -> pd.DataFrame:
    """Every (store, month, flow variation) the simulation panel can display."""
    rows = []
    for record in history.to_dict(orient="records"):
        baseline = PredictionRequest(
            store_id=str(record["store_id"]),
            month_number=int(record["month_number"]),
            rent_per_sqm=float(record["rent_per_sqm"]),
            visitor_flow_thousands=float(record["visitor_flow_thousands"]),
            event_name=str(record["event_name"]),
        )
        for variation in FLOW_VARIATIONS:
            scenario = baseline.model_copy(
                update={
                    "visitor_flow_thousands": baseline.visitor_flow_thousands * (1 + variation / 100)
                }
            )
            result = service.simulate(baseline, scenario)
            rows.append(
                {
                    "store_id": record["store_id"],
                    "month_number": record["month_number"],
                    "variacao_pct": variation,
                    "valor_base": round(result.baseline.value, 2),
                    "valor_cenario": round(result.scenario.value, 2),
                    "diferenca_abs": round(result.absolute_difference, 2),
                    "diferenca_pct": round(result.percentage_difference, 4),
                    "fora_do_dominio": int(result.scenario.out_of_distribution),
                }
            )
    return pd.DataFrame(rows)


def _pca_diagnostics(settings: Settings) -> pd.DataFrame:
    config = json.loads(
        (settings.artifacts_dir / "pca" / "pca_config.json").read_text(encoding="utf-8")
    )
    return pd.DataFrame(
        [
            {
                "kmo": config["kmo_overall"],
                "bartlett_estatistica": config["bartlett_statistic"],
                "bartlett_p": config["bartlett_p_value"],
                "observacoes": config["observations"],
                "interpretacao": config["interpretation"],
            }
        ]
    )


def export_support_data(settings: Settings | None = None) -> dict[str, str]:
    settings = settings or load_settings()
    history = pd.read_parquet(settings.gold_dir / "dashboard_metrics.parquet")
    service = PredictionService(settings)
    directory = _target_directory(settings)

    written: dict[str, str] = {}
    for name, frame in (
        (FORECAST_FILE, _forecast(service, history)),
        (SCENARIO_FILE, _scenarios(service, history)),
        (PCA_FILE, _pca_diagnostics(settings)),
    ):
        path = directory / name
        frame.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
        written[name] = str(path)
    return written
