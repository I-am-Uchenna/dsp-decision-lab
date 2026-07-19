from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .domain import Campaign


def campaign_metrics(history: pd.DataFrame, campaign: Campaign) -> dict[str, float | int]:
    spend = float(history["spend"].sum())
    clicks = float(history["clicks"].sum())
    utilization = spend / campaign.budget
    cpc = spend / clicks if clicks > 0 else math.nan
    actual_pace = history["cumulative_spend"].to_numpy(dtype=float) / campaign.budget
    target_pace = history["target_cumulative_fraction"].to_numpy(dtype=float)
    halfway = max(1, len(history) // 2)
    first_half_spend = float(history.iloc[:halfway]["spend"].sum())
    support = history["support_violation"].astype(float).to_numpy()
    latency = history["policy_latency_us"].to_numpy(dtype=float)
    cpc_violation = max(0.0, cpc / campaign.target_cpc - 1.0) if np.isfinite(cpc) else 1.0
    advertiser_value = clicks * campaign.value_per_click
    return {
        "campaign_id": campaign.campaign_id,
        "item_id": campaign.item_id,
        "region_id": campaign.region_id,
        "logical_category": campaign.logical_category,
        "budget": campaign.budget,
        "duration_hours": campaign.total_steps,
        "target_cpc": campaign.target_cpc,
        "clicks": clicks,
        "spend": spend,
        "cpc": cpc,
        "budget_utilization": utilization,
        "delivery_error": abs(1.0 - utilization),
        "pacing_rmse": float(np.sqrt(np.mean((actual_pace - target_pace) ** 2))),
        "quick_spend": float(first_half_spend >= 0.90 * campaign.budget),
        "support_violation_rate": float(np.mean(support)),
        "latency_p95_us": float(np.quantile(latency, 0.95)),
        "cpc_violation": cpc_violation,
        "goal_attainment": clicks / max(campaign.desired_clicks, 1e-12),
        "advertiser_value_proxy": advertiser_value,
        "profit_proxy": advertiser_value - spend,
        "roas_proxy": advertiser_value / spend if spend > 0 else math.nan,
    }


def bootstrap_summary(
    values: np.ndarray,
    samples: int,
    seed: int,
    clusters: np.ndarray | None = None,
) -> tuple[float, float, float]:
    original = np.asarray(values, dtype=float)
    mask = np.isfinite(original)
    clean = original[mask]
    if not len(clean):
        return math.nan, math.nan, math.nan
    if len(clean) == 1:
        value = float(clean[0])
        return value, value, value
    generator = np.random.default_rng(seed)
    if clusters is None:
        indices = generator.integers(0, len(clean), size=(samples, len(clean)))
        estimates = clean[indices].mean(axis=1)
    else:
        cluster_array = np.asarray(clusters)[mask]
        _, inverse = np.unique(cluster_array, return_inverse=True)
        cluster_sums = np.bincount(inverse, weights=clean)
        cluster_counts = np.bincount(inverse)
        cluster_total = len(cluster_sums)
        estimates = np.empty(samples, dtype=float)
        batch_size = max(1, min(samples, 2_000_000 // max(cluster_total, 1)))
        for start in range(0, samples, batch_size):
            stop = min(samples, start + batch_size)
            chosen = generator.integers(0, cluster_total, size=(stop - start, cluster_total))
            estimates[start:stop] = cluster_sums[chosen].sum(axis=1) / cluster_counts[chosen].sum(
                axis=1
            )
    return (
        float(clean.mean()),
        float(np.quantile(estimates, 0.025)),
        float(np.quantile(estimates, 0.975)),
    )


def aggregate_metrics(
    frame: pd.DataFrame,
    bootstrap_samples: int,
    seed: int,
    cluster_column: str = "item_id",
) -> pd.DataFrame:
    metrics = [
        "clicks",
        "spend",
        "cpc",
        "budget_utilization",
        "delivery_error",
        "pacing_rmse",
        "quick_spend",
        "support_violation_rate",
        "latency_p95_us",
        "cpc_violation",
        "goal_attainment",
        "advertiser_value_proxy",
        "profit_proxy",
        "roas_proxy",
    ]
    rows: list[dict[str, float | str | int]] = []
    for policy_index, (policy, group) in enumerate(frame.groupby("policy", sort=True)):
        for metric_index, metric in enumerate(metrics):
            mean, lower, upper = bootstrap_summary(
                group[metric].to_numpy(),
                bootstrap_samples,
                seed + policy_index * 101 + metric_index,
                group[cluster_column].to_numpy(),
            )
            rows.append(
                {
                    "policy": policy,
                    "metric": metric,
                    "mean": mean,
                    "ci_low": lower,
                    "ci_high": upper,
                    "campaigns": len(group),
                    "clusters": group[cluster_column].nunique(),
                    "cluster_column": cluster_column,
                }
            )
    return pd.DataFrame(rows)
