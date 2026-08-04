from pathlib import Path

from shopping_ai.analytics.eda import run_eda
from shopping_ai.analytics.pca import run_pca
from shopping_ai.evaluation.harness import run_harness
from shopping_ai.settings import Settings

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_harness_scores_versioned_cases(tmp_path: Path) -> None:
    settings = Settings(root=REPOSITORY_ROOT)
    run_eda(settings)
    run_pca(settings)
    result = run_harness(
        settings=settings,
        cases_path=REPOSITORY_ROOT / "data" / "eval" / "agent_cases.jsonl",
    )
    assert result["cases"] == 40
    assert all(value == 1.0 for value in result["metrics"].values())
    assert set(result["metrics_by_category"]) == {
        "analytics",
        "causal_safety",
        "entities",
        "forecast",
        "grounding",
        "historical",
        "periods",
        "recovery",
        "refusal",
        "scenario",
    }
