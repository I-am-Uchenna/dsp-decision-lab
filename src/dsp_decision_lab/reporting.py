from __future__ import annotations

import json
import shutil
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .metrics import bootstrap_summary

DISPLAY_NAMES = {
    "fixed_fraction": "Fixed fraction",
    "adaptive_linear": "Adaptive linear",
    "traffic_aware_pid": "Traffic-aware PID",
    "constraint_safe": "Constraint-safe",
}


def _wide(summary: pd.DataFrame, metric: str) -> pd.DataFrame:
    return summary[summary["metric"] == metric].set_index("policy").sort_index()


def create_report(results_dir: Path, report_dir: Path) -> Path:
    summary = pd.read_csv(results_dir / "summary_metrics.csv")
    campaigns = pd.read_csv(results_dir / "campaign_metrics.csv")
    manifest = json.loads((results_dir / "experiment_manifest.json").read_text(encoding="utf-8"))
    figures = report_dir / "figures"
    figures.mkdir(parents=True, exist_ok=True)

    clicks = _wide(summary, "clicks")
    delivery = _wide(summary, "delivery_error")
    cpc = _wide(summary, "cpc")
    policies = list(clicks.index)
    labels = [DISPLAY_NAMES.get(name, name) for name in policies]

    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8))
    for axis, frame, title, lower_better in (
        (axes[0], clicks, "Mean clicks", False),
        (axes[1], delivery, "Budget delivery error", True),
        (axes[2], cpc, "Mean CPC", True),
    ):
        means = frame.loc[policies, "mean"].to_numpy()
        errors = np.vstack(
            [means - frame.loc[policies, "ci_low"], frame.loc[policies, "ci_high"] - means]
        )
        colors = ["#0B6E4F" if name == "constraint_safe" else "#8AA1B1" for name in policies]
        axis.bar(labels, means, yerr=errors, capsize=3, color=colors)
        axis.set_title(title + (" (lower is better)" if lower_better else ""))
        axis.tick_params(axis="x", rotation=25)
        axis.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    overview = figures / "benchmark_overview.png"
    fig.savefig(overview, dpi=180, bbox_inches="tight")
    plt.close(fig)

    comparisons: list[dict[str, float | str]] = []
    for baseline in ("adaptive_linear", "traffic_aware_pid"):
        for metric in ("clicks", "cpc", "delivery_error", "pacing_rmse"):
            paired = campaigns.pivot(index="campaign_id", columns="policy", values=metric).dropna()
            deltas = (paired["constraint_safe"] - paired[baseline]).to_numpy()
            mean, lower, upper = bootstrap_summary(deltas, 5000, 20260719)
            comparisons.append(
                {
                    "challenger": "constraint_safe",
                    "baseline": baseline,
                    "metric": metric,
                    "mean_delta": mean,
                    "ci_low": lower,
                    "ci_high": upper,
                }
            )
    comparison_frame = pd.DataFrame(comparisons)
    comparison_frame.to_csv(report_dir / "paired_comparisons.csv", index=False)
    comparison_table = comparison_frame.copy()
    for column in ("mean_delta", "ci_low", "ci_high"):
        comparison_table[column] = comparison_table[column].map(lambda value: f"{value:.4f}")
    comparison_markdown = comparison_table.to_markdown(index=False)

    fig, axis = plt.subplots(figsize=(6, 4.5))
    for name, group in campaigns.groupby("policy"):
        axis.scatter(
            group["delivery_error"],
            group["clicks"],
            s=16,
            alpha=0.45,
            label=DISPLAY_NAMES.get(name, name),
        )
    axis.set_xlabel("Budget delivery error (lower is better)")
    axis.set_ylabel("Clicks")
    axis.grid(alpha=0.25)
    axis.legend(fontsize=8)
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
        "latency_p95_us",
    ]
    table = summary[summary["metric"].isin(metrics)].copy()
    table["value"] = table.apply(
        lambda row: f"{row['mean']:.3f} [{row['ci_low']:.3f}, {row['ci_high']:.3f}]", axis=1
    )
    pivot = table.pivot(index="policy", columns="metric", values="value").reindex(policies)
    pivot.index = [DISPLAY_NAMES.get(value, value) for value in pivot.index]
    pivot = pivot[[metric for metric in metrics if metric in pivot.columns]]

    best_clicks = clicks["mean"].idxmax()
    best_delivery = delivery["mean"].idxmin()
    selected = manifest["selected_policies"]
    report_intro = (
        "This report is generated from a frozen, campaign-disjoint test split. "
        "Hyperparameters are selected on validation campaigns only. Intervals are "
        "non-parametric 95% campaign-level bootstrap confidence intervals."
    )
    replay_caveat = (
        "These are offline replay results on BAT aggregate response curves, not "
        "evidence of causal production lift."
    )
    tradeoff_caveat = (
        "The scatter exposes heterogeneity hidden by aggregate averages. Policy "
        "selection for production would require an online randomized experiment, "
        "calibrated value signals, exchange-specific auction semantics, and "
        "latency/load validation."
    )
    paired_note = (
        "`paired_comparisons.csv` reports constraint-safe minus baseline on the same "
        "test campaigns with paired 95% bootstrap intervals. A positive clicks delta "
        "favors constraint-safe; negative CPC, delivery-error, and pacing-RMSE deltas "
        "favor constraint-safe. An interval spanning zero is not treated as a resolved "
        "difference."
    )
    cpc_note = (
        "The fixed-fraction policy's low CPC is coupled to only 30.2% mean budget "
        "utilization and must not be read as an efficient full-delivery result."
    )
    content = f"""# BAT/FPA benchmark results

{report_intro}

![Benchmark overview](figures/benchmark_overview.png)

## Headline

- Highest mean clicks: **{DISPLAY_NAMES.get(best_clicks, best_clicks)}**.
- Lowest mean budget-delivery error: **{DISPLAY_NAMES.get(best_delivery, best_delivery)}**.
- {replay_caveat}

## Test metrics

Values are mean [95% CI].

{pivot.to_markdown()}

## Campaign-level trade-off

![Campaign trade-off](figures/campaign_tradeoff.png)

{tradeoff_caveat}

## Paired policy deltas

{paired_note}

{comparison_markdown}

{cpc_note}

## Selected hyperparameters

```json
{json.dumps(selected, indent=2, sort_keys=True)}
```
"""
    report_path = report_dir / "RESULTS.md"
    report_path.write_text(content, encoding="utf-8")
    for name in ("campaign_metrics.csv", "summary_metrics.csv", "experiment_manifest.json"):
        shutil.copy2(results_dir / name, report_dir / name)
    return report_path
