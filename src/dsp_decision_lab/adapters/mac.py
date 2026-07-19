from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class MACColumns:
    event_id: str = "event_id"
    request_id: str = "request_id"
    timestamp: str = "timestamp"
    conversion: str = "conversion"
    attributed_value: str = "attributed_value"
    delay_seconds: str = "delay_seconds"


def normalize_mac_values(frame: pd.DataFrame, columns: MACColumns | None = None) -> pd.DataFrame:
    """Normalize delayed multi-attribution labels into a value-signal contract."""
    mapping = columns or MACColumns()
    source = {
        "event_id": mapping.event_id,
        "request_id": mapping.request_id,
        "timestamp": mapping.timestamp,
        "conversion": mapping.conversion,
        "attributed_value": mapping.attributed_value,
        "delay_seconds": mapping.delay_seconds,
    }
    missing = set(source.values()) - set(frame.columns)
    if missing:
        raise ValueError(f"MAC input missing mapped columns: {sorted(missing)}")
    result = pd.DataFrame({target: frame[column] for target, column in source.items()})
    numeric = ["timestamp", "conversion", "attributed_value", "delay_seconds"]
    for column in numeric:
        result[column] = pd.to_numeric(result[column], errors="raise")
        if not np.isfinite(result[column].to_numpy(dtype=float)).all():
            raise ValueError(f"{column} must be finite")
        if (result[column] < 0).any():
            raise ValueError(f"{column} must be non-negative")
    if result[["event_id", "request_id", "timestamp"]].isna().any().any():
        raise ValueError("MAC identifiers and timestamps cannot be null")
    return result
