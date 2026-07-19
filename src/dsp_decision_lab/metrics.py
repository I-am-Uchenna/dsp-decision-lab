from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .domain import Campaign


def campaign_metrics(
    history: pd.DataFrame, campaign: Campaign, target_cpc: float
) -> dict[str, float]:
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
    cpc_violation = max(0.0, cpc / target_cpc - 1.0) if np.isfinite(cpc) else 1.0
    return {
        "campaign_id": float(campaign.campaign_id),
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
    }


def add_utility(frame: pd.DataFrame, delivery_penalty: float, cpc_penalty: float) -> pd.DataFrame:
    result = frame.copy()
    result["utility_score"] = (
        np.log1p(result["clicks"])
        - delivery_penalty * result["delivery_error"]
        - cpc_penalty * result["cpc_violation"]
    )
    return result


def bootstrap_summary(values: np.ndarray, samples: int, seed: int) -> tuple[float, float, float]:
    clean = np.asarray(values, dtype=float)
    clean = clean[np.isfinite(clean)]
    if not len(clean):
        return math.nan, math.nan, math.nan
    if len(clean) == 1:
        value = float(clean[0])
        return value, value, value
    generator = np.random.default_rng(seed)
    indices = generator.integers(0, len(clean), size=(samples, len(clean)))
    estimates = clean[indices].mean(axis=1)
    return (
        float(clean.mean()),
        float(np.quantile(estimates, 0.025)),
        float(np.quantile(estimates, 0.975)),
    )


def aggregate_metrics(frame: pd.DataFrame, bootstrap_samples: int, seed: int) -> pd.DataFrame:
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
        "utility_score",
    ]
    rows: list[dict[str, float | str | int]] = []
    for policy_index, (policy, group) in enumerate(frame.groupby("policy", sort=True)):
        for metric_index, metric in enumerate(metrics):
            mean, lower, upper = bootstrap_summary(
                group[metric].to_numpy(),
                bootstrap_samples,
                seed + policy_index * 101 + metric_index,
            )
            rows.append(
                {
                    "policy": policy,
                    "metric": metric,
                    "mean": mean,
                    "ci_low": lower,
                    "ci_high": upper,
                    "campaigns": len(group),
                }
            )
    return pd.DataFrame(rows)
