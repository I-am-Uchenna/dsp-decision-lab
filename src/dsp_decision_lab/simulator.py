from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter_ns

import numpy as np
import pandas as pd

from .domain import BidContext, Campaign, StepOutcome
from .policies import BidPolicy, price_to_bin
from .traffic import TrafficPlan

SURPLUS_COLUMNS = [
    "AuctionWinBidSurplus",
    "AuctionVisibilitySurplus",
    "AuctionClicksSurplus",
    "AuctionContactsSurplus",
]


@dataclass(frozen=True)
class IndexedWindow:
    price_bins: np.ndarray
    cumulative_surplus: np.ndarray

    @property
    def max_supported_price_bin(self) -> int | None:
        return int(self.price_bins[-1]) if len(self.price_bins) else None


def index_campaign_stats(stats: pd.DataFrame, campaign: Campaign) -> dict[int, IndexedWindow]:
    step_numbers = ((stats["period"] - campaign.aligned_start) // 3600).astype(int)
    windows: dict[int, IndexedWindow] = {}
    for step, group in stats.assign(_step=step_numbers).groupby("_step", sort=False):
        ordered = group.sort_values("contact_price_bin", kind="stable")
        windows[int(step)] = IndexedWindow(
            price_bins=ordered["contact_price_bin"].to_numpy(dtype=float),
            cumulative_surplus=np.cumsum(ordered[SURPLUS_COLUMNS].to_numpy(dtype=float), axis=0),
        )
    return windows


def simulate_indexed_step(
    window: IndexedWindow | None, bid: float, auction_type: str = "FPA"
) -> StepOutcome:
    bid_bin = price_to_bin(bid)
    position = (
        int(np.searchsorted(window.price_bins, bid_bin, side="right") - 1)
        if window is not None
        else -1
    )
    totals = (
        window.cumulative_surplus[position]
        if window is not None and position >= 0
        else np.zeros(len(SURPLUS_COLUMNS), dtype=float)
    )
    win_bid, visibility, clicks, contacts = map(float, totals)
    if auction_type == "FPA":
        spend = contacts * bid
    elif auction_type == "VCG":
        spend = win_bid
    else:
        raise ValueError("auction_type must be FPA or VCG")
    return StepOutcome(
        spend=spend,
        visibility=visibility,
        clicks=clicks,
        contacts=contacts,
        bid=float(bid),
        bid_price_bin=bid_bin,
        max_supported_price_bin=(window.max_supported_price_bin if window is not None else None),
    )


def simulate_step(stats_window: pd.DataFrame, bid: float, auction_type: str = "FPA") -> StepOutcome:
    bid_bin = price_to_bin(bid)
    eligible = stats_window[stats_window["contact_price_bin"] <= bid_bin]
    totals = (
        eligible[SURPLUS_COLUMNS].sum()
        if not eligible.empty
        else pd.Series(0.0, index=SURPLUS_COLUMNS)
    )
    contacts = float(totals["AuctionContactsSurplus"])
    if auction_type == "FPA":
        spend = contacts * bid
    elif auction_type == "VCG":
        spend = float(totals["AuctionWinBidSurplus"])
    else:
        raise ValueError("auction_type must be FPA or VCG")
    max_supported = int(stats_window["contact_price_bin"].max()) if not stats_window.empty else None
    return StepOutcome(
        spend=float(spend),
        visibility=float(totals["AuctionVisibilitySurplus"]),
        clicks=float(totals["AuctionClicksSurplus"]),
        contacts=contacts,
        bid=float(bid),
        bid_price_bin=bid_bin,
        max_supported_price_bin=max_supported,
    )


def simulate_campaign(
    campaign: Campaign,
    stats: pd.DataFrame,
    policy: BidPolicy,
    traffic_plan: TrafficPlan,
    auction_type: str = "FPA",
    indexed_windows: dict[int, IndexedWindow] | None = None,
) -> pd.DataFrame:
    policy.reset(campaign)
    targets = traffic_plan.cumulative_targets(campaign)
    balance = campaign.budget
    cumulative_spend = cumulative_clicks = cumulative_visibility = 0.0
    previous_bid = previous_spend = previous_clicks = 0.0
    rows: list[dict[str, float | int | bool]] = []
    windows = indexed_windows or index_campaign_stats(stats, campaign)

    for step in range(campaign.total_steps):
        timestamp = campaign.aligned_start + step * 3600
        context = BidContext(
            campaign=campaign,
            step=step,
            timestamp=timestamp,
            balance=balance,
            cumulative_spend=cumulative_spend,
            cumulative_clicks=cumulative_clicks,
            cumulative_visibility=cumulative_visibility,
            previous_bid=previous_bid,
            previous_spend=previous_spend,
            previous_clicks=previous_clicks,
            target_cumulative_fraction=float(targets[step]),
        )
        started = perf_counter_ns()
        bid = max(0.0, float(policy.bid(context)))
        latency_us = (perf_counter_ns() - started) / 1_000.0
        raw = simulate_indexed_step(windows.get(step), bid, auction_type)
        scale = min(1.0, balance / raw.spend) if raw.spend > 0 else 1.0
        spend = raw.spend * scale
        clicks = raw.clicks * scale
        visibility = raw.visibility * scale
        contacts = raw.contacts * scale
        balance = max(0.0, balance - spend)
        cumulative_spend += spend
        cumulative_clicks += clicks
        cumulative_visibility += visibility
        rows.append(
            {
                "campaign_id": campaign.campaign_id,
                "step": step,
                "timestamp": timestamp,
                "bid": bid,
                "bid_price_bin": raw.bid_price_bin,
                "max_supported_price_bin": raw.max_supported_price_bin,
                "support_violation": bool(
                    raw.max_supported_price_bin is not None
                    and raw.bid_price_bin > raw.max_supported_price_bin
                ),
                "spend": spend,
                "clicks": clicks,
                "visibility": visibility,
                "contacts": contacts,
                "cumulative_spend": cumulative_spend,
                "cumulative_clicks": cumulative_clicks,
                "balance": balance,
                "target_cumulative_fraction": float(targets[step]),
                "policy_latency_us": latency_us,
            }
        )
        previous_bid, previous_spend, previous_clicks = bid, spend, clicks
    return pd.DataFrame(rows)
