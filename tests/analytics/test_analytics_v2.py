from __future__ import annotations

from pathlib import Path

import pandas as pd

from shopping_ai.analytics.eda import run_eda
from shopping_ai.analytics.pca import run_pca
from shopping_ai.data.pipeline import run_pipeline
from shopping_ai.settings import Settings

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_eda_and_pca_publish_reproducible_artifacts(tmp_path: Path) -> None:
    settings = Settings(root=tmp_path)
    run_pipeline(REPOSITORY_ROOT / "data" / "raw" / "base_shopping.csv", settings)

    eda = run_eda(settings)
    pca = run_pca(settings)

    assert all(path.exists() for path in eda.values())
    assert all(path.exists() for path in pca.values())
    variance = pd.read_csv(pca["variance"])
    assert abs(variance["explained_variance_ratio"].sum() - 1) < 1e-10
    assert variance["cumulative_variance_ratio"].is_monotonic_increasing
