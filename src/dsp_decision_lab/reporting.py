# ruff: noqa: E501
from __future__ import annotations

import json
import math
import shutil
from pathlib import Path
from statistics import NormalDist

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .metrics import bootstrap_summary

DISPLAY_NAMES = {
    "fixed_fraction": "Fixed fraction",
    "adaptive_linear": "BAT adaptive linear",
    "traffic_aware_pid": "Traffic-aware PID",
    "constraint_safe": "Constraint-safe",
    "constraint_no_dual": "Constraint-safe: no dual",
    "constraint_no_risk": "Constraint-safe: no risk",
    "constraint_no_urgency": "Constraint-safe: no urgency",
    "two_stage_guarded": "Two-stage guarded",
    "hindsight_static": "Hindsight static (diagnostic)",
}
CORE_POLICIES = [
    "adaptive_linear",
    "constraint_safe",
    "fixed_fraction",
    "traffic_aware_pid",
    "two_stage_guarded",
    "hindsight_static",
]


def _wide(summary: pd.DataFrame, metric: str) -> pd.DataFrame:
    return summary[summary["metric"] == metric].set_index("policy").sort_index()


def _normal_p_value(values: np.ndarray, clusters: np.ndarray) -> float:
    frame = pd.DataFrame({"value": values, "cluster": clusters}).dropna()
    cluster_count = frame["cluster"].nunique()
    if cluster_count < 2:
        return math.nan
    mean = float(frame["value"].mean())
    scores = (frame["value"] - mean).groupby(frame["cluster"]).sum().to_numpy()
    standard_error = math.sqrt(
        cluster_count / (cluster_count - 1) * float(np.square(scores).sum())
    ) / len(frame)
    if standard_error <= 0:
        return 0.0 if mean != 0 else 1.0
    z_score = abs(mean / standard_error)
    return float(2.0 * (1.0 - NormalDist().cdf(z_score)))


def _holm_adjust(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    result["p_holm"] = math.nan
    valid = result["p_value"].dropna().sort_values()
    previous = 0.0
    total = len(valid)
    for rank, (index, value) in enumerate(valid.items()):
        adjusted = min(1.0, max(previous, (total - rank) * value))
        result.loc[index, "p_holm"] = adjusted
        previous = adjusted
    return result


def _paired_comparisons(campaigns: pd.DataFrame, samples: int, seed: int) -> pd.DataFrame:
    comparisons: list[dict[str, float | str]] = []
    metadata = campaigns[["campaign_id", "item_id"]].drop_duplicates("campaign_id")
    for challenger in ("constraint_safe", "two_stage_guarded"):
        for baseline in ("adaptive_linear", "traffic_aware_pid"):
            for metric in (
                "clicks",
                "cpc",
                "delivery_error",
                "pacing_rmse",
                "profit_proxy",
            ):
                paired = campaigns.pivot(index="campaign_id", columns="policy", values=metric)
                paired = paired.join(metadata.set_index("campaign_id")).dropna(
                    subset=[challenger, baseline]
                )
                deltas = (paired[challenger] - paired[baseline]).to_numpy(dtype=float)
                clusters = paired["item_id"].to_numpy()
                mean, lower, upper = bootstrap_summary(
                    deltas, samples, seed + len(comparisons), clusters
                )
                comparisons.append(
                    {
                        "challenger": challenger,
                        "baseline": baseline,
                        "metric": metric,
                        "mean_delta": mean,
                        "ci_low": lower,
                        "ci_high": upper,
                        "p_value": _normal_p_value(deltas, clusters),
                    }
                )
    return _holm_adjust(pd.DataFrame(comparisons))


def create_report(results_dir: Path, report_dir: Path) -> Path:
    summary = pd.read_csv(results_dir / "summary_metrics.csv")
    campaigns = pd.read_csv(results_dir / "campaign_metrics.csv")
    subgroups = pd.read_csv(results_dir / "subgroup_metrics.csv")
    manifest = json.loads((results_dir / "experiment_manifest.json").read_text(encoding="utf-8"))
    figures = report_dir / "figures"
    figures.mkdir(parents=True, exist_ok=True)

    policies = [name for name in CORE_POLICIES if name in set(campaigns["policy"])]
    clicks = _wide(summary, "clicks").reindex(policies)
    delivery = _wide(summary, "delivery_error").reindex(policies)
    profit = _wide(summary, "profit_proxy").reindex(policies)
    labels = [DISPLAY_NAMES.get(name, name) for name in policies]

    fig, axes = plt.subplots(1, 3, figsize=(14, 4.2))
    for axis, frame, title, lower_better in (
        (axes[0], clicks, "Mean clicks", False),
        (axes[1], delivery, "Budget delivery error", True),
        (axes[2], profit, "Advertiser profit proxy", False),
    ):
        means = frame["mean"].to_numpy()
        errors = np.vstack([means - frame["ci_low"], frame["ci_high"] - means])
        colors = [
            "#7353BA"
            if name == "hindsight_static"
            else "#0B6E4F"
            if name == "two_stage_guarded"
            else "#8AA1B1"
            for name in policies
        ]
        axis.bar(labels, means, yerr=errors, capsize=3, color=colors)
        axis.set_title(title + (" (lower is better)" if lower_better else ""))
        axis.tick_params(axis="x", rotation=28, labelsize=8)
        axis.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    overview = figures / "benchmark_overview.png"
    fig.savefig(overview, dpi=180, bbox_inches="tight")
    plt.close(fig)

    comparisons = _paired_comparisons(
        campaigns,
        int(manifest["config"]["experiment"]["bootstrap_samples"]),
        int(manifest["config"]["experiment"]["seed"]),
    )
    comparisons.to_csv(report_dir / "paired_comparisons.csv", index=False)
    comparison_table = comparisons.copy()
    for column in ("mean_delta", "ci_low", "ci_high"):
        comparison_table[column] = comparison_table[column].map(lambda value: f"{value:.4f}")
    for column in ("p_value", "p_holm"):
        comparison_table[column] = comparison_table[column].map(
            lambda value: "<0.0001" if value < 0.0001 else f"{value:.4f}"
        )

    fig, axis = plt.subplots(figsize=(6.5, 4.8))
    for name in policies:
        group = campaigns[campaigns["policy"] == name]
        axis.scatter(
            group["delivery_error"],
            group["clicks"],
            s=12,
            alpha=0.25,
            label=DISPLAY_NAMES.get(name, name),
        )
    axis.set_xlabel("Budget delivery error (lower is better)")
    axis.set_ylabel("Clicks")
    axis.grid(alpha=0.25)
    axis.legend(fontsize=7)
    fig.tight_layout()
    frontier = figures / "campaign_tradeoff.png"
    fig.savefig(frontier, dpi=180, bbox_inches="tight")
    plt.close(fig)

    metrics = [
        "clicks",
        "cpc",
        "budget_utilization",
        "pacing_rmse",
        "quick_spend",
        "profit_proxy",
        "latency_p95_us",
    ]
    table = summary[summary["metric"].isin(metrics) & summary["policy"].isin(policies)].copy()
    table["value"] = table.apply(
        lambda row: f"{row['mean']:.3f} [{row['ci_low']:.3f}, {row['ci_high']:.3f}]",
        axis=1,
    )
    pivot = table.pivot(index="policy", columns="metric", values="value").reindex(policies)
    pivot.index = [DISPLAY_NAMES.get(value, value) for value in pivot.index]
    pivot = pivot[[metric for metric in metrics if metric in pivot.columns]]

    ablation_policies = [
        name for name in summary["policy"].unique() if name.startswith("constraint_")
    ]
    ablation = summary[
        summary["policy"].isin(ablation_policies)
        & summary["metric"].isin(["clicks", "budget_utilization", "quick_spend", "profit_proxy"])
    ].copy()
    ablation["mean"] = ablation["mean"].map(lambda value: f"{value:.3f}")
    ablation_table = ablation.pivot(index="policy", columns="metric", values="mean")
    ablation_table.index = [DISPLAY_NAMES.get(value, value) for value in ablation_table.index]

    deployable = clicks.drop(index="hindsight_static", errors="ignore")
    best_clicks = deployable["mean"].idxmax()
    best_delivery = delivery.drop(index="hindsight_static", errors="ignore")["mean"].idxmin()
    split_sizes = {name: len(values) for name, values in manifest["split"]["splits"].items()}
    group_sizes = {
        name: len(values) for name, values in manifest["split"].get("groups", {}).items()
    }
    selected = manifest["selected_policies"]
    gates = manifest["config"]["selection"]
    guarded_subgroups = subgroups[
        (subgroups["policy"] == "two_stage_guarded") & (subgroups["campaigns"] >= 30)
    ].copy()
    if guarded_subgroups.empty:
        subgroup_audit = "No subgroup met the 30-campaign reporting threshold."
    else:
        misses = pd.concat(
            [
                (gates["min_budget_utilization"] - guarded_subgroups["budget_utilization"])
                .clip(lower=0)
                / gates["min_budget_utilization"],
                (guarded_subgroups["quick_spend"] - gates["max_quick_spend_rate"])
                .clip(lower=0)
                / gates["max_quick_spend_rate"],
                (guarded_subgroups["cpc_violation"] - gates["max_mean_cpc_violation"])
                .clip(lower=0)
                / gates["max_mean_cpc_violation"],
            ],
            axis=1,
        )
        guarded_subgroups["worst_normalized_gate_miss"] = misses.max(axis=1)
        worst = guarded_subgroups.loc[
            guarded_subgroups.groupby("dimension")["worst_normalized_gate_miss"].idxmax(),
            [
                "dimension",
                "segment",
                "campaigns",
                "clicks",
                "budget_utilization",
                "cpc_violation",
                "quick_spend",
                "worst_normalized_gate_miss",
            ],
        ].copy()
        for column in (
            "clicks",
            "budget_utilization",
            "cpc_violation",
            "quick_spend",
            "worst_normalized_gate_miss",
        ):
            worst[column] = worst[column].map(lambda value: f"{value:.3f}")
        subgroup_audit = worst.to_markdown(index=False)
    feasible_policies: list[str] = []
    for policy in deployable.index:
        policy_metrics = {
            row.metric: row["mean"]
            for _, row in summary[summary["policy"] == policy].iterrows()
        }
        if (
            policy_metrics["budget_utilization"] >= gates["min_budget_utilization"]
            and policy_metrics["quick_spend"] <= gates["max_quick_spend_rate"]
            and policy_metrics["cpc_violation"] <= gates["max_mean_cpc_violation"]
        ):
            feasible_policies.append(policy)
    best_feasible = (
        max(feasible_policies, key=lambda name: float(clicks.loc[name, "mean"]))
        if feasible_policies
        else None
    )
    chosen_parameters = selected.get("two_stage_guarded", {})
    chosen_audit = next(
        (
            row
            for row in manifest["tuning_audit"]
            if row["family"] == "two_stage_guarded"
            and row["parameters"] == chosen_parameters
        ),
        None,
    )
    fixed_util = float(
        summary[
            (summary["policy"] == "fixed_fraction") & (summary["metric"] == "budget_utilization")
        ]["mean"].iloc[0]
    )

    content = f"""# BAT/FPA benchmark results

This report uses an item-group-disjoint frozen test split. Hyperparameters are selected on validation groups only. Intervals are 95% item-cluster bootstrap intervals. The run uses {split_sizes["train"]:,} training, {split_sizes["validation"]:,} validation, and {split_sizes["test"]:,} test campaigns across {group_sizes.get("train", 0):,}/{group_sizes.get("validation", 0):,}/{group_sizes.get("test", 0):,} item groups.

![Benchmark overview](figures/benchmark_overview.png)

## Headline

- Joint-feasible policy under the aggregate gates, selected on validation and confirmed on test: **{DISPLAY_NAMES.get(best_feasible, best_feasible) if best_feasible else 'None'}**.
- Highest mean clicks without enforcing all gates: **{DISPLAY_NAMES.get(best_clicks, best_clicks)}**.
- Lowest mean budget-delivery error: **{DISPLAY_NAMES.get(best_delivery, best_delivery)}**.
- The selected two-stage validation candidate was feasible: **{bool(chosen_audit and chosen_audit['feasible'])}**.
- `Hindsight static` selects a bid with full future knowledge and is a diagnostic, never a deployment candidate.
- These are offline BAT aggregate-response replays, not causal production lift.

## Frozen-test metrics

Values are mean [95% cluster CI]. `profit_proxy = clicks * campaign_target_cpc - spend`; it is transparent but not a replacement for advertiser conversion value.

{pivot.to_markdown()}

## Campaign-level trade-off

![Campaign trade-off](figures/campaign_tradeoff.png)

## Paired guarded-policy comparisons

Rows report challenger minus baseline on identical campaigns. Positive clicks/profit favors the challenger; negative CPC, delivery error, and pacing RMSE favors the challenger. `p_value` uses a campaign-weighted cluster-robust normal approximation; `p_holm` adjusts the comparison family using Holm's procedure.

{comparison_table.to_markdown(index=False)}

The fixed-fraction policy's CPC must be interpreted with its {fixed_util:.1%} mean budget utilization; underdelivery is not efficiency.

## Controller ablations

{ablation_table.to_markdown()}

## Guarded-policy subgroup stress test

For each dimension, this table shows the worst gate miss among two-stage-guarded segments with at least 30 campaigns. `worst_normalized_gate_miss = 0` means all three aggregate thresholds are also met in that segment. These are diagnostic slices without multiplicity-adjusted inference; they are not evidence of subgroup safety.

{subgroup_audit}

## Selected hyperparameters

```json
{json.dumps(selected, indent=2, sort_keys=True)}
```

Subgroup results by budget, duration, region, and category are available in `subgroup_metrics.csv`. Policy selection for production still requires exchange-specific shadow deployment, calibrated conversion value, randomized testing, privacy enforcement, and p99 load validation.
"""
    report_path = report_dir / "RESULTS.md"
    report_path.write_text(content, encoding="utf-8")
    for name in (
        "campaign_metrics.csv",
        "summary_metrics.csv",
        "subgroup_metrics.csv",
        "experiment_manifest.json",
    ):
        shutil.copy2(results_dir / name, report_dir / name)
    return report_path
