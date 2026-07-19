from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Campaign:
    campaign_id: int
    item_id: int
    loc_id: int
    region_id: int
    logical_category: float
    microcat_ext: int
    start: int
    end: int
    budget: float

    @property
    def aligned_start(self) -> int:
        return (self.start // 3600) * 3600

    @property
    def total_steps(self) -> int:
        return max(1, (self.end - self.aligned_start + 3599) // 3600)


@dataclass(frozen=True)
class BidContext:
    campaign: Campaign
    step: int
    timestamp: int
    balance: float
    cumulative_spend: float
    cumulative_clicks: float
    cumulative_visibility: float
    previous_bid: float
    previous_spend: float
    previous_clicks: float
    target_cumulative_fraction: float


@dataclass(frozen=True)
class StepOutcome:
    spend: float
    visibility: float
    clicks: float
    contacts: float
    bid: float
    bid_price_bin: int
    max_supported_price_bin: int | None
