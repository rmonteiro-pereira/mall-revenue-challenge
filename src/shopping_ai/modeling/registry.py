"""Approved predictor strategies and their factories."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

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
    "sales_lag1",
    "visitor_flow_lag1",
    "visitor_flow_rolling_3",
    "visitor_flow_growth_lag1",
)
CATEGORICAL_FEATURES = ("store_category",)
FEATURES = (*NUMERIC_FEATURES, *CATEGORICAL_FEATURES)
NOWCAST_NUMERIC_FEATURES = ("rent_per_sqm", "visitor_flow_thousands")
NOWCAST_CATEGORICAL_FEATURES = ("store_category",)
NOWCAST_FEATURES = (*NOWCAST_NUMERIC_FEATURES, *NOWCAST_CATEGORICAL_FEATURES)


def _preprocessor(
    *,
    numeric_features: tuple[str, ...] = NUMERIC_FEATURES,
    categorical_features: tuple[str, ...] = CATEGORICAL_FEATURES,
    splines: bool = False,
) -> ColumnTransformer:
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
            ("numeric", Pipeline(numeric_steps), list(numeric_features)),
            ("categorical", categorical, list(categorical_features)),
        ]
    )


def build_dummy() -> Pipeline:
    return Pipeline([("preprocess", _preprocessor()), ("model", DummyRegressor(strategy="mean"))])


def build_bayesian_ridge() -> Pipeline:
    return Pipeline([("preprocess", _preprocessor()), ("model", BayesianRidge())])


def build_nowcast_bayesian_ridge() -> Pipeline:
    return Pipeline(
        [
            (
                "preprocess",
                _preprocessor(
                    numeric_features=NOWCAST_NUMERIC_FEATURES,
                    categorical_features=NOWCAST_CATEGORICAL_FEATURES,
                ),
            ),
            ("model", BayesianRidge()),
        ]
    )


def build_gam() -> Pipeline:
    return Pipeline([("preprocess", _preprocessor(splines=True)), ("model", Ridge(alpha=10.0))])


def build_catboost() -> CatBoostRegressor:
    return CatBoostRegressor(
        iterations=120,
        depth=3,
        learning_rate=0.03,
        l2_leaf_reg=10.0,
        loss_function="RMSE",
        eval_metric="RMSE",
        random_seed=42,
        verbose=False,
        allow_writing_files=False,
        cat_features=list(CATEGORICAL_FEATURES),
        thread_count=-1,
    )


class Predictor(Protocol):
    """Interface mínima compartilhada pelos candidatos (Pipeline sklearn ou CatBoost)."""

    def fit(self, X: Any, y: Any) -> Any: ...

    def predict(self, X: Any) -> Any: ...


PREDICTOR_REGISTRY: dict[str, Callable[[], Predictor]] = {
    "dummy": build_dummy,
    "bayesian_ridge": build_bayesian_ridge,
    "gam": build_gam,
    "catboost": build_catboost,
}


def create_predictor(name: str) -> Predictor:
    try:
        return PREDICTOR_REGISTRY[name]()
    except KeyError as exc:
        raise ValueError(f"Unknown predictor: {name}") from exc
