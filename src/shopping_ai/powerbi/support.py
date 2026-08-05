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
HOLDOUT_FILE = "holdout_final.csv"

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
        observed_flow = float(record["visitor_flow_thousands"])
        baseline = PredictionRequest(
            store_id=str(record["store_id"]),
            month_number=int(record["month_number"]),
            rent_per_sqm=float(record["rent_per_sqm"]),
            visitor_flow_thousands=observed_flow,
            event_name=str(record["event_name"]),
        )
        for variation in FLOW_VARIATIONS:
            scaled = observed_flow * (1 + variation / 100)
            scenario = baseline.model_copy(update={"visitor_flow_thousands": scaled})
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


def _holdout(settings: Settings) -> pd.DataFrame:
    """One row: the champion's final-holdout metrics, straight from the published metadata.

    The holdout MAE is the honest headline (selection windows are easier), so the executive card
    reads from here and the selection MAE becomes the footnote — same hierarchy as the web.
    """
    metadata = json.loads(
        (settings.artifacts_dir / "models" / "champion_metadata.json").read_text(encoding="utf-8")
    )
    holdout = metadata["final_holdout"]
    return pd.DataFrame(
        [
            {
                "modelo": metadata["model_name"],
                "estrategia": holdout["strategy"],
                "mae": round(holdout["mae"], 2),
                "rmse": round(holdout["rmse"], 2),
                "r2": round(holdout["r2"], 4),
                "smape": round(holdout["smape"], 4),
                "vies": round(holdout["bias"], 2),
                "cobertura_residual": round(holdout["residual_band_coverage"], 4),
            }
        ]
    )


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


def _brl(value: float) -> str:
    return f"R$ {value:,.0f}".replace(",", ".")


def _expected_values(
    settings: Settings, history: pd.DataFrame, forecast: pd.DataFrame, scenarios: pd.DataFrame
) -> str:
    """The number each visual must show, computed by pandas from the same sources.

    If ``Vendas/m² média`` comes out 100× larger on screen, the culture trap caught the import;
    text with ``Ã`` is the encoding trap; months out of calendar order lost ``sortByColumn``.
    """
    leaderboard = pd.read_csv(settings.artifacts_dir / "models" / "model_leaderboard.csv")
    champion = leaderboard.sort_values("mae").iloc[0]
    holdout = _holdout(settings).iloc[0]
    by_store = history.groupby("store_name")["sales_per_sqm"].mean().sort_values(ascending=False)
    december = history[history["month_number"] == 12]["sales_per_sqm"].mean()
    march = history[history["month_number"] == 3]["sales_per_sqm"].mean()
    annual = history["sales_per_sqm"].mean()
    ten_percent = scenarios[scenarios["variacao_pct"] == 10]["diferenca_pct"].mean()
    lines = [
        "# Valores esperados — conferir contra a tela",
        "",
        "Gerado por `shopping powerbi export`; recalculado em pandas a partir das MESMAS fontes",
        "que as partições M leem. Divergir daqui é erro de importação, não opinião.",
        "",
        "## 1 · Visão executiva (sem filtro)",
        "",
        f"- Vendas/m² média: **{_brl(annual)}** — 100× maior é a armadilha de cultura",
        f"- Aluguel/m² médio: **{_brl(history['rent_per_sqm'].mean())}**",
        f"- Fluxo registrado: **{history['visitor_flow_thousands'].sum():.1f} mil**".replace(
            ".", ","
        ),
        f"- Previsão · Jan +1: **{_brl(forecast['valor'].mean())}** "
        f"(IC95 {_brl(forecast['ic_baixo'].mean())}–{_brl(forecast['ic_alto'].mean())})",
        f"- Registros no contexto: **{len(history)}** · {history['store_id'].nunique()} lojas",
        f"- MAE holdout (out–dez): **{_brl(holdout['mae'])}** · seleção "
        f"{_brl(float(leaderboard.set_index('model').loc[holdout['modelo'], 'mae']))} "
        f"· modelo {holdout['modelo']}",
        f"- Melhor loja: **{by_store.index[0]}** ({_brl(by_store.iloc[0])}/m²); "
        f"pior: {by_store.index[-1]} ({_brl(by_store.iloc[-1])}/m²)",
        f"- Índice sazonal de vendas: Dez **{100 * december / annual:.0f}**, "
        f"Mar **{100 * march / annual:.0f}** — Janeiro à esquerda, Dezembro à direita",
        f"- Simulação com variação +10%: diferença média **{ten_percent:+.1f}%**".replace(
            ".", ","
        ),
        "",
        "## 2 · Estrutura (PCA)",
        "",
    ]
    pca = _pca_diagnostics(settings).iloc[0]
    variance = pd.read_csv(settings.artifacts_dir / "pca" / "explained_variance.csv")
    lines += [
        f"- KMO global: **{pca['kmo']:.3f}**".replace(".", ",", 1),
        f"- Bartlett p-valor: **{pca['bartlett_p']:.2e}**",
        f"- Variância em PC1: **{100 * variance.iloc[0]['explained_variance_ratio']:.1f}%**"
        .replace(".", ","),
        f"- Observações: **{int(pca['observacoes'])}**",
        "",
        "## 3 · Modelo e cenário",
        "",
        f"- Leaderboard ordenado por MAE: {', '.join(leaderboard.sort_values('mae')['model'])}",
        f"- MAE do campeão na seleção: **{champion['mae']:.2f}** "
        f"(IC {champion['mae_ci_low']:.0f}–{champion['mae_ci_high']:.0f})",
        f"- MAE do campeão no holdout final: **{holdout['mae']:.2f}** "
        f"(estratégia {holdout['estrategia']})",
        "- O simulador fica em branco até UMA variação ser escolhida no slicer — igual à web,",
        "  onde nenhum impacto aparece antes de consultar a API.",
        "",
    ]
    return "\n".join(lines)


def export_support_data(settings: Settings | None = None) -> dict[str, str]:
    settings = settings or load_settings()
    history = pd.read_parquet(settings.gold_dir / "dashboard_metrics.parquet")
    service = PredictionService(settings)
    directory = _target_directory(settings)

    forecast = _forecast(service, history)
    scenarios = _scenarios(service, history)
    written: dict[str, str] = {}
    for name, frame in (
        (FORECAST_FILE, forecast),
        (SCENARIO_FILE, scenarios),
        (PCA_FILE, _pca_diagnostics(settings)),
        (HOLDOUT_FILE, _holdout(settings)),
    ):
        path = directory / name
        frame.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
        written[name] = str(path)

    expected = settings.root / "powerbi" / "VALORES-ESPERADOS.md"
    expected.write_text(
        _expected_values(settings, history, forecast, scenarios), encoding="utf-8", newline="\n"
    )
    written["VALORES-ESPERADOS.md"] = str(expected)
    return written
