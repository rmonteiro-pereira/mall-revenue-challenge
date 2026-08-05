"""PCA with diagnostics and bootstrap stability."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from scipy.stats import chi2
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

from shopping_ai.settings import Settings, load_settings

PCA_COLUMNS = (
    "rent_per_sqm",
    "sales_lag1",
    "visitor_flow_lag1",
    "month_sin",
    "month_cos",
    "promotional_period",
    "rent_increased",
)


def bartlett_sphericity(values: np.ndarray) -> tuple[float, float]:
    n_samples, n_features = values.shape
    determinant = max(
        float(np.linalg.det(np.corrcoef(values, rowvar=False))), float(np.finfo(float).eps)
    )
    statistic = -(n_samples - 1 - (2 * n_features + 5) / 6) * np.log(determinant)
    degrees = n_features * (n_features - 1) / 2
    return float(statistic), float(chi2.sf(statistic, degrees))


def kmo(values: np.ndarray) -> tuple[float, np.ndarray]:
    correlation = np.corrcoef(values, rowvar=False)
    inverse = np.linalg.pinv(correlation)
    scale = np.sqrt(np.outer(np.diag(inverse), np.diag(inverse)))
    partial = -inverse / scale
    np.fill_diagonal(partial, 0)
    corr_sq = correlation**2
    partial_sq = partial**2
    np.fill_diagonal(corr_sq, 0)
    per_variable = corr_sq.sum(axis=0) / (corr_sq.sum(axis=0) + partial_sq.sum(axis=0))
    overall = corr_sq.sum() / (corr_sq.sum() + partial_sq.sum())
    return float(overall), per_variable


def _bootstrap_loadings(
    values: np.ndarray,
    reference: np.ndarray,
    clusters: np.ndarray,
    repetitions: int = 300,
) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    unique_clusters = np.unique(clusters)
    samples = []
    for _ in range(repetitions):
        sampled_clusters = rng.choice(
            unique_clusters, size=len(unique_clusters), replace=True
        )
        index = np.concatenate(
            [np.flatnonzero(clusters == cluster) for cluster in sampled_clusters]
        )
        fit = PCA(n_components=values.shape[1]).fit(values[index])
        candidate = fit.components_.T * np.sqrt(fit.explained_variance_)
        _, assignment = linear_sum_assignment(-np.abs(reference.T @ candidate))
        candidate = candidate[:, assignment]
        for component in range(candidate.shape[1]):
            if np.dot(candidate[:, component], reference[:, component]) < 0:
                candidate[:, component] *= -1
        samples.append(candidate)
    stack = np.stack(samples)
    rows = []
    for variable_index, variable in enumerate(PCA_COLUMNS):
        for component in range(stack.shape[2]):
            values_for_loading = stack[:, variable_index, component]
            rows.append(
                {
                    "variable": variable,
                    "component": f"PC{component + 1}",
                    "mean": values_for_loading.mean(),
                    "std": values_for_loading.std(ddof=1),
                    "ci_low": np.quantile(values_for_loading, 0.025),
                    "ci_high": np.quantile(values_for_loading, 0.975),
                }
            )
    return pd.DataFrame(rows)


def _parallel_analysis(values: np.ndarray, repetitions: int = 500) -> np.ndarray:
    rng = np.random.default_rng(42)
    random_eigenvalues = []
    for _ in range(repetitions):
        random = rng.normal(size=values.shape)
        random_eigenvalues.append(PCA(n_components=values.shape[1]).fit(random).explained_variance_)
    return np.quantile(np.stack(random_eigenvalues), 0.95, axis=0)


def run_pca(settings: Settings | None = None) -> dict[str, Path]:
    settings = settings or load_settings()
    source = settings.gold_dir / "model_features.parquet"
    if not source.exists():
        raise FileNotFoundError("Model features not found. Run `shopping pipeline` first.")
    frame = pd.read_parquet(source)
    pca_frame = frame.dropna(subset=list(PCA_COLUMNS)).copy()
    scaler = StandardScaler()
    scaled = scaler.fit_transform(pca_frame[list(PCA_COLUMNS)])
    model = PCA(n_components=len(PCA_COLUMNS)).fit(scaled)
    scores = model.transform(scaled)
    loadings = model.components_.T * np.sqrt(model.explained_variance_)
    components = [f"PC{index + 1}" for index in range(len(PCA_COLUMNS))]
    communalities = np.cumsum(loadings**2, axis=1)
    bartlett_stat, bartlett_p = bartlett_sphericity(scaled)
    kmo_overall, kmo_variables = kmo(scaled)

    output = settings.artifacts_dir / "pca"
    output.mkdir(parents=True, exist_ok=True)
    paths = {
        "config": output / "pca_config.json",
        "variance": output / "explained_variance.csv",
        "eigenvalues": output / "eigenvalues.csv",
        "loadings": output / "loadings.csv",
        "communalities": output / "communalities.csv",
        "contributions": output / "variable_contributions.csv",
        "scores": output / "observation_scores.csv",
        "stability": output / "bootstrap_stability.csv",
        "reconstruction": output / "reconstruction_error.csv",
    }
    config = {
        "variables": list(PCA_COLUMNS),
        "standardization": "StandardScaler",
        "observations": len(pca_frame),
        "excluded_target": "sales_per_sqm",
        "rows_excluded_without_lag": int(len(frame) - len(pca_frame)),
        "bartlett_statistic": bartlett_stat,
        "bartlett_p_value": bartlett_p,
        "kmo_overall": kmo_overall,
        "kmo_per_variable": dict(zip(PCA_COLUMNS, kmo_variables.tolist(), strict=True)),
        "interpretation": (
            "PCA describes covariance structure and is not supervised feature importance. "
            "KMO and Bartlett are descriptive because repeated months within stores are dependent."
        ),
        "bootstrap": "cluster bootstrap by store with component matching and sign alignment",
    }
    paths["config"].write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    pd.DataFrame(
        {
            "component": components,
            "explained_variance_ratio": model.explained_variance_ratio_,
            "cumulative_variance_ratio": np.cumsum(model.explained_variance_ratio_),
        }
    ).to_csv(paths["variance"], index=False)
    parallel = _parallel_analysis(scaled)
    pd.DataFrame(
        {
            "component": components,
            "eigenvalue": model.explained_variance_,
            "parallel_95": parallel,
            "retain_parallel": model.explained_variance_ > parallel,
        }
    ).to_csv(paths["eigenvalues"], index=False)
    pd.DataFrame(loadings, index=PCA_COLUMNS, columns=components).rename_axis("variable").to_csv(
        paths["loadings"]
    )
    pd.DataFrame(communalities, index=PCA_COLUMNS, columns=components).rename_axis(
        "variable"
    ).to_csv(paths["communalities"])
    contribution = 100 * loadings**2 / np.sum(loadings**2, axis=0)
    pd.DataFrame(contribution, index=PCA_COLUMNS, columns=components).rename_axis(
        "variable"
    ).to_csv(paths["contributions"])
    score_frame = pca_frame[["store_id", "month_number", "sales_per_sqm"]].copy()
    score_frame[components] = scores
    score_frame.to_csv(paths["scores"], index=False)
    _bootstrap_loadings(
        scaled, loadings, pca_frame["store_id"].to_numpy()
    ).to_csv(paths["stability"], index=False)
    reconstruction = []
    for count in range(1, len(PCA_COLUMNS) + 1):
        reduced = PCA(n_components=count).fit(scaled)
        rebuilt = reduced.inverse_transform(reduced.transform(scaled))
        reconstruction.append(
            {"components": count, "mean_squared_error": float(np.mean((scaled - rebuilt) ** 2))}
        )
    pd.DataFrame(reconstruction).to_csv(paths["reconstruction"], index=False)
    return paths
