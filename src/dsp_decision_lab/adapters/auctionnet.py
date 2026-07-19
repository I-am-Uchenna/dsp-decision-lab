from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .canonical import validate_auction_events


@dataclass(frozen=True)
class AuctionNetColumns:
    request_id: str = "request_id"
    campaign_id: str = "agent_id"
    timestamp: str = "timestamp"
    bid: str = "bid"
    cost: str = "cost"
    impressions: str = "impression"
    clicks: str = "click"
    conversions: str = "conversion"
    value: str = "value"
    budget: str = "budget"


def normalize_auctionnet(
    frame: pd.DataFrame,
    columns: AuctionNetColumns | None = None,
    mechanism: str = "GSP",
) -> pd.DataFrame:
    """Normalize an AuctionNet trajectory without assuming a particular file layout."""
    mapping = columns or AuctionNetColumns()
    source = {
        "request_id": mapping.request_id,
        "campaign_id": mapping.campaign_id,
        "timestamp": mapping.timestamp,
        "bid": mapping.bid,
        "cost": mapping.cost,
        "impressions": mapping.impressions,
        "clicks": mapping.clicks,
        "conversions": mapping.conversions,
        "value": mapping.value,
        "budget": mapping.budget,
    }
    missing = set(source.values()) - set(frame.columns)
    if missing:
        raise ValueError(f"AuctionNet input missing mapped columns: {sorted(missing)}")
    result = pd.DataFrame({target: frame[column] for target, column in source.items()})
    result["mechanism"] = mechanism.upper()
    return validate_auction_events(result)
