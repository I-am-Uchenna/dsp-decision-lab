from __future__ import annotations

import json
import platform
import sys
from copy import deepcopy
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from .config import LabConfig, SelectionConfig
from .data import BatStore, campaign_from_row, split_manifest
from .metrics import aggregate_metrics, campaign_metrics
from .policies import BidPolicy, FixedBidPolicy, bin_to_price, policy_grid
from .simulator import IndexedWindow, index_campaign_stats, simulate_campaign
from .traffic import TrafficPlan


def _campaign(row: pd.Series, config: LabConfig):
    return campaign_from_row(
        row,
        fixed_target_cpc=config.experiment.target_cpc,
    )


def _evaluate(
    rows: pd.DataFrame,
    stats: dict[int, pd.DataFrame],
    policies: dict[str, BidPolicy],
    config: LabConfig,
    traffic: TrafficPlan,
    indexed: dict[int, dict[int, IndexedWindow]] | None = None,
) -> pd.DataFrame:
    records: list[dict[str, float | str | int]] = []
    for _, row in rows.iterrows():
        campaign = _campaign(row, config)
        campaign_stats = stats[campaign.campaign_id]
        for policy_name, template in policies.items():
            policy = deepcopy(template)
            history = simulate_campaign(
                campaign,
                campaign_stats,
                policy,
                traffic,
                config.data.auction_type,
                indexed[campaign.campaign_id] if indexed is not None else None,
            )
            record = campaign_metrics(history, campaign)
            record["policy"] = policy_name
            records.append(record)
    return pd.DataFrame(records)


def _selection_diagnostics(
    result: pd.DataFrame, selection: SelectionConfig
) -> dict[str, float | bool]:
    utilization = float(result["budget_utilization"].mean())
    quick_spend = float(result["quick_spend"].mean())
    cpc_violation = float(result["cpc_violation"].mean())
    violations = {
        "delivery": max(0.0, selection.min_budget_utilization - utilization)
        / max(selection.min_budget_utilization, 1e-12),
        "quick_spend": max(0.0, quick_spend - selection.max_quick_spend_rate)
        / max(selection.max_quick_spend_rate, 1e-12),
        "cpc": max(0.0, cpc_violation - selection.max_mean_cpc_violation)
        / max(selection.max_mean_cpc_violation, 1e-12),
    }
    return {
        "feasible": max(violations.values()) <= 0.0,
        "worst_normalized_violation": max(violations.values()),
        "delivery_violation": violations["delivery"],
        "quick_spend_violation": violations["quick_spend"],
        "cpc_violation": violations["cpc"],
        "mean_clicks": float(result["clicks"].mean()),
        "mean_profit_proxy": float(result["profit_proxy"].mean()),
    }


def _selection_key(diagnostics: dict[str, float | bool]) -> tuple[float, float, float]:
    return (
        float(diagnostics["worst_normalized_violation"]),
        -float(diagnostics["mean_clicks"]),
        -float(diagnostics["mean_profit_proxy"]),
    )


def _tune(
    validation_rows: pd.DataFrame,
    validation_stats: dict[int, pd.DataFrame],
    config: LabConfig,
    traffic: TrafficPlan,
    indexed: dict[int, dict[int, IndexedWindow]],
) -> tuple[dict[str, BidPolicy], list[dict[str, object]]]:
    selected: dict[str, BidPolicy] = {}
    audit: list[dict[str, object]] = []
    for family, candidates in policy_grid().items():
        best_key = (np.inf, np.inf, np.inf)
        best_policy: BidPolicy | None = None
        for candidate_index, candidate in enumerate(candidates):
            result = _evaluate(
                validation_rows,
                validation_stats,
                {family: candidate},
                config,
                traffic,
                indexed,
            )
            diagnostics = _selection_diagnostics(result, config.selection)
            audit.append(
                {
                    "family": family,
                    "candidate": candidate_index,
                    "parameters": candidate.parameters(),
                    **diagnostics,
                }
            )
            key = _selection_key(diagnostics)
            if key < best_key:
                best_key, best_policy = key, candidate
        if best_policy is None:
            raise RuntimeError(f"No candidate was evaluated for {family}")
        selected[family] = best_policy
    return selected, audit


def _hindsight_static(
    rows: pd.DataFrame,
    stats: dict[int, pd.DataFrame],
    config: LabConfig,
    traffic: TrafficPlan,
    indexed: dict[int, dict[int, IndexedWindow]],
) -> pd.DataFrame:
    """Per-campaign static bid selected with full future knowledge; diagnostic only."""
    records: list[dict[str, float | str | int]] = []
    for _, row in rows.iterrows():
        campaign = _campaign(row, config)
        campaign_stats = stats[campaign.campaign_id]
        bins = np.unique(campaign_stats["contact_price_bin"].to_numpy(dtype=float))
        if len(bins) > 16:
            bins = np.quantile(bins, np.linspace(0.0, 1.0, 16))
        best_key = (np.inf, np.inf, np.inf)
        best_record: dict[str, float | str | int] | None = None
        for price_bin in bins:
            policy = FixedBidPolicy(bin_to_price(float(price_bin)))
            history = simulate_campaign(
                campaign,
                campaign_stats,
                policy,
                traffic,
                config.data.auction_type,
                indexed[campaign.campaign_id],
            )
            record = campaign_metrics(history, campaign)
            diagnostics = _selection_diagnostics(pd.DataFrame([record]), config.selection)
            key = _selection_key(diagnostics)
            if key < best_key:
                best_key, best_record = key, record
        if best_record is None:
            raise RuntimeError(f"No oracle bid candidates for campaign {campaign.campaign_id}")
        best_record["policy"] = "hindsight_static"
        records.append(best_record)
    return pd.DataFrame(records)


def _subgroup_metrics(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    budget_edges = np.unique(result["budget"].quantile([0, 0.25, 0.5, 0.75, 1]).to_numpy())
    duration_edges = np.unique(result["duration_hours"].quantile([0, 0.5, 0.9, 1]).to_numpy())
    if len(budget_edges) > 1:
        result["budget_band"] = pd.cut(result["budget"], budget_edges, include_lowest=True)
    else:
        result["budget_band"] = "all"
    if len(duration_edges) > 1:
        result["duration_band"] = pd.cut(
            result["duration_hours"], duration_edges, include_lowest=True
        )
    else:
        result["duration_band"] = "all"
    frames: list[pd.DataFrame] = []
    for dimension in ("budget_band", "duration_band", "region_id", "logical_category"):
        grouped = (
            result.groupby(["policy", dimension], observed=True)
            .agg(
                campaigns=("campaign_id", "count"),
                clicks=("clicks", "mean"),
                budget_utilization=("budget_utilization", "mean"),
                cpc_violation=("cpc_violation", "mean"),
                quick_spend=("quick_spend", "mean"),
                profit_proxy=("profit_proxy", "mean"),
            )
            .reset_index()
            .rename(columns={dimension: "segment"})
        )
        grouped.insert(1, "dimension", dimension)
        grouped["segment"] = grouped["segment"].astype(str)
        frames.append(grouped)
    return pd.concat(frames, ignore_index=True)


def _index_split(
    rows: pd.DataFrame, stats: dict[int, pd.DataFrame], config: LabConfig
) -> dict[int, dict[int, IndexedWindow]]:
    indexed: dict[int, dict[int, IndexedWindow]] = {}
    for _, row in rows.iterrows():
        campaign = _campaign(row, config)
        indexed[campaign.campaign_id] = index_campaign_stats(stats[campaign.campaign_id], campaign)
    return indexed


def run_experiment(config: LabConfig, output_dir: Path) -> dict[str, Path]:
    store = BatStore(config.data.processed_dir)
    limits = {
        "train": config.experiment.train_campaigns,
        "validation": config.experiment.validation_campaigns,
        "test": config.experiment.test_campaigns,
    }
    splits = store.split_campaigns(
        config.experiment.seed,
        config.experiment.min_hours,
        config.experiment.max_hours,
        limits,
        config.experiment.split_group,
    )
    if splits["validation"].empty or splits["test"].empty:
        raise ValueError("The filtered data did not produce validation and test campaigns")

    output_dir.mkdir(parents=True, exist_ok=True)
    global_weights, region_weights, region_counts = store.learn_traffic_profiles(
        splits["train"]["campaign_id"],
        config.experiment.traffic_region_min_campaigns,
        config.experiment.traffic_shrinkage,
    )
    traffic = TrafficPlan(global_weights, region_weights)
    validation_stats = store.load_stats(splits["validation"]["campaign_id"])
    validation_index = _index_split(splits["validation"], validation_stats, config)
    selected, tuning_audit = _tune(
        splits["validation"], validation_stats, config, traffic, validation_index
    )
    del validation_stats, validation_index

    test_stats = store.load_stats(splits["test"]["campaign_id"])
    test_index = _index_split(splits["test"], test_stats, config)
    campaign_results = _evaluate(splits["test"], test_stats, selected, config, traffic, test_index)
    hindsight = _hindsight_static(splits["test"], test_stats, config, traffic, test_index)
    campaign_results = pd.concat([campaign_results, hindsight], ignore_index=True)
    summary = aggregate_metrics(
        campaign_results,
        config.experiment.bootstrap_samples,
        config.experiment.seed,
        config.experiment.split_group,
    )
    subgroups = _subgroup_metrics(campaign_results)

    campaign_path = output_dir / "campaign_metrics.csv"
    summary_path = output_dir / "summary_metrics.csv"
    subgroup_path = output_dir / "subgroup_metrics.csv"
    campaign_results.to_csv(campaign_path, index=False)
    summary.to_csv(summary_path, index=False)
    subgroups.to_csv(subgroup_path, index=False)

    def portable_path(path: Path) -> str:
        try:
            return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
        except ValueError:
            return path.name

    manifest = {
        "created_at_utc": datetime.now(UTC).isoformat(),
        "python": sys.version,
        "platform": platform.platform(),
        "config": {
            "data": {
                **asdict(config.data),
                "raw_dir": portable_path(config.data.raw_dir),
                "processed_dir": portable_path(config.data.processed_dir),
            },
            "experiment": asdict(config.experiment),
            "selection": asdict(config.selection),
        },
        "split": split_manifest(splits, config.experiment.seed, config.experiment.split_group),
        "selected_policies": {name: policy.parameters() for name, policy in selected.items()},
        "traffic_prior": {
            "source": "Campaign-normalized AuctionCount on training groups only",
            "global_hour_of_week_weights": traffic.weights.tolist(),
            "region_hour_of_week_weights": {
                str(region): weights.tolist() for region, weights in traffic.region_weights.items()
            },
            "training_campaigns_by_region": region_counts,
            "shrinkage": config.experiment.traffic_shrinkage,
        },
        "tuning_audit": tuning_audit,
        "hindsight_policy": (
            "Static bid selected separately for each test campaign with future knowledge; "
            "diagnostic and not deployable."
        ),
        "result_scope": (
            "Group-disjoint frozen test split only; validation scores are not mixed "
            "into reported metrics. Confidence intervals use a group-cluster bootstrap."
        ),
    }
    manifest_path = output_dir / "experiment_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, default=str) + "\n", encoding="utf-8")
    return {
        "campaign_metrics": campaign_path,
        "summary_metrics": summary_path,
        "subgroup_metrics": subgroup_path,
        "manifest": manifest_path,
    }
