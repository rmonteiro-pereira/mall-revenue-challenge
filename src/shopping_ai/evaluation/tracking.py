"""Optional MLflow experiment tracking adapter."""

from __future__ import annotations

from pathlib import Path


def log_evaluation(
    metrics: dict[str, float],
    report_path: Path,
    *,
    tracking_uri: str | None = None,
) -> str | None:
    try:
        import mlflow
    except ImportError:
        return None
    if tracking_uri:
        mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment("shopping-agent-evaluation")
    with mlflow.start_run(run_name="deterministic-agent-harness") as run:
        mlflow.log_params({"agent": "shopping_ai", "evaluation_version": "v1"})
        mlflow.log_metrics(metrics)
        mlflow.log_artifact(str(report_path), artifact_path="evaluation")
        return run.info.run_id
