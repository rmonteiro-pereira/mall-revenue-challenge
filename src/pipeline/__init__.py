"""CH-1 foundation pipeline: ingest -> validate -> clean -> features -> tidy CSVs."""

from src.pipeline.config import PROCESSED_DIR, RAW_FILE, SYNTHETIC_FILE

__all__ = ["PROCESSED_DIR", "RAW_FILE", "SYNTHETIC_FILE"]
