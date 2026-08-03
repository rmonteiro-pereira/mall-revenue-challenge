"""Application settings and repository paths."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True, slots=True)
class Settings:
    root: Path = REPOSITORY_ROOT
    log_level: str = "INFO"
    log_format: str = "console"
    langfuse_enabled: bool = False

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def raw_file(self) -> Path:
        preferred = self.data_dir / "raw" / "shopping.csv"
        legacy = self.data_dir / "raw" / "base_shopping.csv"
        synthetic = self.data_dir / "synthetic" / "base_shopping_synthetic.csv"
        if preferred.exists():
            return preferred
        if legacy.exists():
            return legacy
        return synthetic

    @property
    def bronze_dir(self) -> Path:
        return self.data_dir / "bronze"

    @property
    def quarantine_dir(self) -> Path:
        return self.data_dir / "quarantine"

    @property
    def silver_dir(self) -> Path:
        return self.data_dir / "silver"

    @property
    def gold_dir(self) -> Path:
        return self.data_dir / "gold"

    @property
    def artifacts_dir(self) -> Path:
        return self.root / "artifacts"


def load_settings(root: Path | None = None) -> Settings:
    return Settings(
        root=(root or REPOSITORY_ROOT).resolve(),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        log_format=os.getenv("LOG_FORMAT", "console").lower(),
        langfuse_enabled=os.getenv("LANGFUSE_ENABLED", "false").lower() == "true",
    )
