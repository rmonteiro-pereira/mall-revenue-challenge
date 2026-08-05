"""Read-only analytics facade shared by API and agent tools."""

from __future__ import annotations

import json
from typing import Any, cast

import duckdb
import pandas as pd
import yaml

from shopping_ai.settings import Settings, load_settings


def _records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Every frame served here has string column labels; pandas-stubs only knows Hashable."""
    return cast("list[dict[str, Any]]", frame.to_dict(orient="records"))


class AnalyticsService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or load_settings()

    def _parquet(self, name: str) -> pd.DataFrame:
        path = self.settings.gold_dir / name
        if not path.exists():
            raise FileNotFoundError(f"Required artifact not found: {path}")
        return pd.read_parquet(path)

    def semantic_layer(self) -> dict[str, Any]:
        path = self.settings.root / "configs" / "semantic_layer.yaml"
        return yaml.safe_load(path.read_text(encoding="utf-8"))

    def stores(self) -> list[dict[str, str]]:
        frame = self._parquet("dashboard_metrics.parquet")
        return _records(
            frame[["store_id", "store_name"]].drop_duplicates().sort_values("store_name")
        )

    def history(
        self,
        *,
        store_id: str | None = None,
        month_number: int | None = None,
    ) -> list[dict[str, Any]]:
        frame = self._parquet("dashboard_metrics.parquet")
        if store_id:
            frame = frame[frame["store_id"] == store_id]
        if month_number:
            frame = frame[frame["month_number"] == month_number]
        frame = frame.sort_values(["month_number", "store_id"])
        json_safe = frame.astype(object).where(pd.notna(frame), None)
        return _records(json_safe)

    def query_business_metrics(
        self,
        *,
        analysis: str,
        metric: str,
        store_id: str | None = None,
        month_number: int | None = None,
        comparison_month_number: int | None = None,
        event_name: str | None = None,
        store_category: str | None = None,
        group_by: str | None = None,
    ) -> dict[str, Any]:
        """Compile a typed analytical plan into read-only DuckDB SQL over the gold Parquet."""
        semantic_layer = self.semantic_layer()
        metric_columns = {
            name: definition["column"]
            for name, definition in semantic_layer["measures"].items()
        }
        try:
            column = metric_columns[metric]
        except KeyError as exc:
            raise ValueError(f"Metric is not registered: {metric}") from exc

        path = self.settings.gold_dir / "dashboard_metrics.parquet"
        if not path.exists():
            raise FileNotFoundError(f"Required artifact not found: {path}")
        connection = duckdb.connect(":memory:")
        try:
            connection.read_parquet(str(path)).create_view("business_metrics")
            evidence = [{"type": "gold_table", "name": "dashboard_metrics.parquet"}]
            clauses: list[str] = []
            parameters: list[Any] = []
            for filter_column, filter_value in (
                ("store_id", store_id),
                ("month_number", month_number),
                ("event_name", event_name),
                ("store_category", store_category),
            ):
                if filter_value is not None:
                    clauses.append(f"{filter_column} = ?")
                    parameters.append(filter_value)
            where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
            filters = {
                "store_id": store_id,
                "month_number": month_number,
                "event_name": event_name,
                "store_category": store_category,
            }
            if analysis == "summary":
                row = connection.execute(
                    f"""
                    SELECT count(*) AS count,
                           avg({column}) AS mean,
                           median({column}) AS median,
                           min({column}) AS minimum,
                           max({column}) AS maximum
                    FROM business_metrics{where}
                    """,  # noqa: S608 -- column comes from the closed semantic allowlist above.
                    parameters,
                ).fetchone()
                if row is None or int(row[0]) == 0:
                    raise ValueError("No historical observations match the requested filters.")
                return {
                    "analysis": analysis,
                    "metric": metric,
                    "filters": filters,
                    "count": int(row[0]),
                    "mean": float(row[1]),
                    "median": float(row[2]),
                    "minimum": float(row[3]),
                    "maximum": float(row[4]),
                    "evidence": evidence,
                }
            if analysis == "dimension_breakdown":
                dimensions = {
                    "store": ("store_id", "store_name"),
                    "month": ("month_number", "month_name"),
                    "event": ("event_name", "event_name"),
                    "category": ("store_category", "store_category"),
                }
                if group_by not in dimensions:
                    raise ValueError("Dimension breakdown requires a registered group_by value.")
                key_column, label_column = dimensions[group_by]
                rows = connection.execute(
                    f"""
                    SELECT {key_column}, {label_column}, count(*) AS count,
                           avg({column}) AS value
                    FROM business_metrics{where}
                    GROUP BY {key_column}, {label_column}
                    ORDER BY value DESC, {label_column} ASC
                    """,  # noqa: S608 -- all identifiers come from closed semantic allowlists.
                    parameters,
                ).fetchall()
                members = semantic_layer["dimensions"][group_by].get("members", {})
                return {
                    "analysis": analysis,
                    "metric": metric,
                    "group_by": group_by,
                    "filters": filters,
                    "groups": [
                        {
                            "key": row[0],
                            "label": members.get(str(row[0]), {}).get("label", row[1]),
                            "count": int(row[2]),
                            "value": float(row[3]),
                        }
                        for row in rows
                    ],
                    "evidence": evidence,
                }
            if analysis == "store_ranking":
                rows = connection.execute(
                    f"""
                    SELECT store_id, store_name, avg({column}) AS value
                    FROM business_metrics
                    GROUP BY store_id, store_name
                    ORDER BY value DESC, store_name ASC
                    """  # noqa: S608 -- column comes from the closed semantic allowlist above.
                ).fetchall()
                return {
                    "analysis": analysis,
                    "metric": metric,
                    "ranking": [
                        {"store_id": row[0], "store_name": row[1], "value": float(row[2])}
                        for row in rows
                    ],
                    "evidence": evidence,
                }
            if analysis == "period_comparison":
                if month_number is None or comparison_month_number is None:
                    raise ValueError("Period comparisons require two months.")
                rows = connection.execute(
                    f"""
                    SELECT month_number, avg({column}) AS value
                    FROM business_metrics
                    WHERE month_number IN (?, ?)
                    GROUP BY month_number
                    """,  # noqa: S608 -- column comes from the closed semantic allowlist above.
                    [month_number, comparison_month_number],
                ).fetchall()
                values = {int(row[0]): float(row[1]) for row in rows}
                if month_number not in values or comparison_month_number not in values:
                    raise ValueError("No observations match both requested months.")
                first = values[month_number]
                second = values[comparison_month_number]
                difference = second - first
                return {
                    "analysis": analysis,
                    "metric": metric,
                    "month_a": month_number,
                    "month_b": comparison_month_number,
                    "month_a_mean": first,
                    "month_b_mean": second,
                    "absolute_difference": difference,
                    "percentage_difference": 0.0 if first == 0 else 100 * difference / first,
                    "evidence": evidence,
                }
            raise ValueError(f"Analysis is not registered: {analysis}")
        finally:
            connection.close()

    def eda_summary(self) -> dict[str, Any]:
        path = self.settings.artifacts_dir / "eda" / "data_profile.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def pca(self) -> dict[str, Any]:
        directory = self.settings.artifacts_dir / "pca"
        return {
            "config": json.loads((directory / "pca_config.json").read_text(encoding="utf-8")),
            "explained_variance": pd.read_csv(directory / "explained_variance.csv").to_dict(
                orient="records"
            ),
            "loadings": pd.read_csv(directory / "loadings.csv").to_dict(orient="records"),
        }

    def leaderboard(self) -> list[dict[str, Any]]:
        path = self.settings.artifacts_dir / "models" / "model_leaderboard.csv"
        return _records(pd.read_csv(path))

    def validation_predictions(
        self, *, model: str | None = None, store_id: str | None = None
    ) -> list[dict[str, Any]]:
        model_dir = self.settings.artifacts_dir / "models"
        frame = pd.read_parquet(model_dir / "validation_predictions.parquet")
        if model is None:
            metadata = json.loads((model_dir / "champion_metadata.json").read_text("utf-8"))
            model = metadata["model_name"]
        frame = frame[frame["model"] == model]
        if store_id:
            frame = frame[frame["store_id"] == store_id]
        return _records(frame.sort_values(["month_number", "store_id"]))

    def metadata(self) -> dict[str, Any]:
        model_path = self.settings.artifacts_dir / "models" / "champion_metadata.json"
        model = json.loads(model_path.read_text(encoding="utf-8")) if model_path.exists() else None
        return {
            "dataset": "shopping_performance",
            "target": "sales_per_sqm",
            "grain": "store_month",
            "model": model,
            "limitations": [
                "Store area is unavailable, so total revenue cannot be calculated.",
                "Only one annual cycle is available.",
                "Month and event are perfectly confounded.",
            ],
        }
