"""The support CSVs are the model speaking inside Power BI: these tests keep both voices equal.

``export_support_data`` runs against a temporary root (Settings drives every path), and each
surface is then compared with the very service the API uses: the exported number and the runtime
number must be the same number, not two estimates of it.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from shopping_ai.modeling.service import PredictionRequest, PredictionService
from shopping_ai.powerbi.support import (
    FORECAST_EVENT,
    FORECAST_FILE,
    HOLDOUT_FILE,
    PCA_FILE,
    SCENARIO_FILE,
    SUPPORT_DIRECTORY,
    export_support_data,
)
from shopping_ai.settings import REPOSITORY_ROOT, Settings

#: Everything the exporter and the PredictionService read, relative to the repository root.
REQUIRED_ARTIFACTS = (
    "data/gold/dashboard_metrics.parquet",
    "data/gold/model_features.parquet",
    "artifacts/models/champion_model.joblib",
    "artifacts/models/conditional_nowcast_model.joblib",
    "artifacts/models/champion_metadata.json",
    "artifacts/models/model_leaderboard.csv",
    "artifacts/pca/pca_config.json",
    "artifacts/pca/explained_variance.csv",
)

TOLERANCE = 1e-6


@pytest.fixture(scope="module")
def export(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Run the real export once against an isolated root and share it across the module."""
    root = tmp_path_factory.mktemp("support_root")
    for relative in REQUIRED_ARTIFACTS:
        source = REPOSITORY_ROOT / relative
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    settings = Settings(root=root)
    written = export_support_data(settings)
    return {"root": root, "settings": settings, "written": written}


def _support_frame(export: dict[str, Any], name: str) -> pd.DataFrame:
    return pd.read_csv(export["root"] / "powerbi" / SUPPORT_DIRECTORY / name)


def test_export_writes_the_four_csvs_and_the_expected_values(export: dict[str, Any]) -> None:
    directory = export["root"] / "powerbi" / SUPPORT_DIRECTORY
    for name in (FORECAST_FILE, SCENARIO_FILE, PCA_FILE, HOLDOUT_FILE):
        assert name in export["written"]
        path = Path(export["written"][name])
        assert path == directory / name
        assert path.is_file() and path.stat().st_size > 0
    expected = Path(export["written"]["VALORES-ESPERADOS.md"])
    assert expected == export["root"] / "powerbi" / "VALORES-ESPERADOS.md"
    content = expected.read_text(encoding="utf-8")
    assert "Valores esperados" in content
    assert "MAE holdout" in content
    # Nothing leaked into the repository: the exporter wrote only under the temporary root.
    for path in export["written"].values():
        assert Path(path).is_relative_to(export["root"])


def test_exported_scenarios_equal_the_prediction_service(export: dict[str, Any]) -> None:
    """The gate the file exists for: exported scenario rows ≡ what the API would answer."""
    settings = export["settings"]
    service = PredictionService(settings)
    history = pd.read_parquet(settings.gold_dir / "dashboard_metrics.parquet")
    scenarios = _support_frame(export, SCENARIO_FILE)
    stores = sorted(history["store_id"].unique())[:3]
    months = (4, 8, 12)
    for store_id, month_number in zip(stores, months, strict=True):
        record = history[
            (history["store_id"] == store_id) & (history["month_number"] == month_number)
        ].iloc[0]
        observed_flow = float(record["visitor_flow_thousands"])
        baseline = PredictionRequest(
            store_id=store_id,
            month_number=month_number,
            rent_per_sqm=float(record["rent_per_sqm"]),
            visitor_flow_thousands=observed_flow,
            event_name=str(record["event_name"]),
        )
        for variation in (-20, 10, 30):
            scenario = baseline.model_copy(
                update={"visitor_flow_thousands": observed_flow * (1 + variation / 100)}
            )
            result = service.simulate(baseline, scenario)
            row = scenarios[
                (scenarios["store_id"] == store_id)
                & (scenarios["month_number"] == month_number)
                & (scenarios["variacao_pct"] == variation)
            ]
            assert len(row) == 1, (store_id, month_number, variation)
            row = row.iloc[0]
            assert row["valor_base"] == pytest.approx(
                round(result.baseline.value, 2), abs=TOLERANCE
            )
            assert row["valor_cenario"] == pytest.approx(
                round(result.scenario.value, 2), abs=TOLERANCE
            )
            assert row["diferenca_abs"] == pytest.approx(
                round(result.absolute_difference, 2), abs=TOLERANCE
            )
            assert row["diferenca_pct"] == pytest.approx(
                round(result.percentage_difference, 4), abs=TOLERANCE
            )
            assert int(row["fora_do_dominio"]) == int(result.scenario.out_of_distribution)


def test_exported_forecast_equals_the_prediction_service(export: dict[str, Any]) -> None:
    settings = export["settings"]
    service = PredictionService(settings)
    history = pd.read_parquet(settings.gold_dir / "dashboard_metrics.parquet")
    forecast = _support_frame(export, FORECAST_FILE)
    target_month = int(history["month_number"].max()) % 12 + 1
    for store_id in sorted(history["store_id"].unique())[:2]:
        latest = (
            history[history["store_id"] == store_id].sort_values("month_number").iloc[-1]
        )
        result = service.predict(
            PredictionRequest(
                store_id=store_id,
                month_number=target_month,
                rent_per_sqm=float(latest["rent_per_sqm"]),
                event_name=FORECAST_EVENT,
                forecast_horizon=1,
            )
        )
        row = forecast[forecast["store_id"] == store_id]
        assert len(row) == 1
        row = row.iloc[0]
        assert int(row["mes_alvo"]) == target_month
        assert row["valor"] == pytest.approx(round(result.value, 2), abs=TOLERANCE)
        assert row["ic_baixo"] == pytest.approx(
            round(result.prediction_interval[0], 2), abs=TOLERANCE
        )
        assert row["ic_alto"] == pytest.approx(
            round(result.prediction_interval[1], 2), abs=TOLERANCE
        )
        assert int(row["fora_do_dominio"]) == int(result.out_of_distribution)
        assert row["model_version"] == result.model_version


def test_exported_holdout_equals_the_champion_metadata(export: dict[str, Any]) -> None:
    settings = export["settings"]
    metadata = json.loads(
        (settings.artifacts_dir / "models" / "champion_metadata.json").read_text(encoding="utf-8")
    )
    holdout = metadata["final_holdout"]
    frame = _support_frame(export, HOLDOUT_FILE)
    assert len(frame) == 1
    row = frame.iloc[0]
    assert row["modelo"] == metadata["model_name"]
    assert row["estrategia"] == holdout["strategy"]
    assert row["mae"] == pytest.approx(round(holdout["mae"], 2), abs=TOLERANCE)
    assert row["rmse"] == pytest.approx(round(holdout["rmse"], 2), abs=TOLERANCE)
    assert row["r2"] == pytest.approx(round(holdout["r2"], 4), abs=TOLERANCE)
    assert row["smape"] == pytest.approx(round(holdout["smape"], 4), abs=TOLERANCE)
    assert row["vies"] == pytest.approx(round(holdout["bias"], 2), abs=TOLERANCE)
    assert row["cobertura_residual"] == pytest.approx(
        round(holdout["residual_band_coverage"], 4), abs=TOLERANCE
    )
