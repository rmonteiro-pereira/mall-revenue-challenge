"""Approved predictor strategies and their factories."""

from __future__ import annotations

from collections.abc import Callable

from catboost import CatBoostRegressor
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import BayesianRidge, Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, SplineTransformer, StandardScaler

TARGET = "sales_per_sqm"
NUMERIC_FEATURES = (
    "rent_per_sqm",
    "visitor_flow_thousands",
    "month_sin",
    "month_cos",
    "visitor_flow_promotional",
)
CATEGORICAL_FEATURES = ("store_id", "event_group")
FEATURES = (*NUMERIC_FEATURES, *CATEGORICAL_FEATURES)


def _preprocessor(*, splines: bool = False) -> ColumnTransformer:
    numeric_steps: list[tuple[str, object]] = [("impute", SimpleImputer(strategy="median"))]
    if splines:
        numeric_steps.append(
            ("splines", SplineTransformer(n_knots=4, degree=2, include_bias=False))
        )
    numeric_steps.append(("scale", StandardScaler()))
    categorical = Pipeline(
        [
            ("impute", SimpleImputer(strategy="most_frequent")),
            ("encode", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    return ColumnTransformer(
        [
            ("numeric", Pipeline(numeric_steps), list(NUMERIC_FEATURES)),
            ("categorical", categorical, list(CATEGORICAL_FEATURES)),
        ]
    )


def build_dummy() -> Pipeline:
    return Pipeline([("preprocess", _preprocessor()), ("model", DummyRegressor(strategy="mean"))])


def build_bayesian_ridge() -> Pipeline:
    return Pipeline([("preprocess", _preprocessor()), ("model", BayesianRidge())])


def build_gam() -> Pipeline:
    return Pipeline([("preprocess", _preprocessor(splines=True)), ("model", Ridge(alpha=10.0))])


def build_catboost() -> CatBoostRegressor:
    return CatBoostRegressor(
        iterations=120,
        depth=3,
        learning_rate=0.03,
        l2_leaf_reg=10.0,
        loss_function="RMSE",
        eval_metric="MAE",
        random_seed=42,
        verbose=False,
        allow_writing_files=False,
        cat_features=list(CATEGORICAL_FEATURES),
        thread_count=-1,
    )


PREDICTOR_REGISTRY: dict[str, Callable[[], object]] = {
    "dummy": build_dummy,
    "bayesian_ridge": build_bayesian_ridge,
    "gam": build_gam,
    "catboost": build_catboost,
}


def create_predictor(name: str) -> object:
    try:
        return PREDICTOR_REGISTRY[name]()
    except KeyError as exc:
        raise ValueError(f"Unknown predictor: {name}") from exc
