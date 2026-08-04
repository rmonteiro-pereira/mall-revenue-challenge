"""Power BI delivery: emit the PBIP project, export its support data, verify both."""

from __future__ import annotations

from shopping_ai.powerbi.verify import PowerBIIntegrityError, model_fields, verify_powerbi

__all__ = [
    "PowerBIIntegrityError",
    "build_powerbi",
    "export_support_data",
    "model_fields",
    "verify_powerbi",
]


def build_powerbi(*args, **kwargs):  # noqa: ANN002, ANN003, ANN201
    from shopping_ai.powerbi.build import build_powerbi as implementation

    return implementation(*args, **kwargs)


def export_support_data(*args, **kwargs):  # noqa: ANN002, ANN003, ANN201
    from shopping_ai.powerbi.support import export_support_data as implementation

    return implementation(*args, **kwargs)
