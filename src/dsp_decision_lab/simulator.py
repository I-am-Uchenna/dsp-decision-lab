from __future__ import annotations

from time import perf_counter_ns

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
) -> pd.DataFrame:
    policy.reset(campaign)
    targets = traffic_plan.cumulative_targets(campaign)
    balance = campaign.budget
    cumulative_spend = cumulative_clicks = cumulative_visibility = 0.0
    previous_bid = previous_spend = previous_clicks = 0.0
    rows: list[dict[str, float | int | bool]] = []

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
        window = stats[(stats["period"] >= timestamp) & (stats["period"] < timestamp + 3600)]
        raw = simulate_step(window, bid, auction_type)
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
