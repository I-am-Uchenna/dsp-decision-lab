from __future__ import annotations

import numpy as np
import pandas as pd

AUCTION_COLUMNS = [
    "request_id",
    "campaign_id",
    "timestamp",
    "bid",
    "cost",
    "impressions",
    "clicks",
    "conversions",
    "value",
    "budget",
    "mechanism",
]

NON_NEGATIVE_COLUMNS = [
    "timestamp",
    "bid",
    "cost",
    "impressions",
    "clicks",
    "conversions",
    "value",
    "budget",
]


def validate_auction_events(frame: pd.DataFrame) -> pd.DataFrame:
    missing = set(AUCTION_COLUMNS) - set(frame.columns)
    if missing:
        raise ValueError(f"canonical auction events missing columns: {sorted(missing)}")
    result = frame[AUCTION_COLUMNS].copy()
    if result[["request_id", "campaign_id", "timestamp", "mechanism"]].isna().any().any():
        raise ValueError("canonical identifiers, timestamps, and mechanisms cannot be null")
    for column in NON_NEGATIVE_COLUMNS:
        result[column] = pd.to_numeric(result[column], errors="raise")
        if not np.isfinite(result[column].to_numpy(dtype=float)).all():
            raise ValueError(f"{column} must be finite")
        if (result[column] < 0).any():
            raise ValueError(f"{column} must be non-negative")
    if not result["mechanism"].isin({"FPA", "GSP", "VCG"}).all():
        raise ValueError("mechanism must be FPA, GSP, or VCG")
    if (result["clicks"] > result["impressions"]).any():
        raise ValueError("clicks cannot exceed impressions")
    if (result["cost"] > result["bid"]).any():
        raise ValueError("winning cost cannot exceed bid")
    return result
