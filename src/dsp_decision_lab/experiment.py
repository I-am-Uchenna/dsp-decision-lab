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

from .config import LabConfig
from .data import BatStore, campaign_from_row, split_manifest
from .metrics import add_utility, aggregate_metrics, campaign_metrics
from .policies import BidPolicy, policy_grid
from .simulator import simulate_campaign
from .traffic import TrafficPlan


def _evaluate(
    rows: pd.DataFrame,
    stats: dict[int, pd.DataFrame],
    policies: dict[str, BidPolicy],
    config: LabConfig,
    traffic: TrafficPlan,
) -> pd.DataFrame:
    records: list[dict[str, float | str]] = []
    for _, row in rows.iterrows():
        campaign = campaign_from_row(row)
        campaign_stats = stats[campaign.campaign_id]
        for policy_name, template in policies.items():
            policy = deepcopy(template)
            history = simulate_campaign(
                campaign, campaign_stats, policy, traffic, config.data.auction_type
            )
            record = campaign_metrics(history, campaign, config.experiment.target_cpc)
            record["policy"] = policy_name
            records.append(record)
    return add_utility(
        pd.DataFrame(records),
        config.selection.delivery_penalty,
        config.selection.cpc_penalty,
    )


def _tune(
    validation_rows: pd.DataFrame,
    validation_stats: dict[int, pd.DataFrame],
    config: LabConfig,
    traffic: TrafficPlan,
) -> tuple[dict[str, BidPolicy], list[dict[str, object]]]:
    selected: dict[str, BidPolicy] = {}
    audit: list[dict[str, object]] = []
    for family, candidates in policy_grid(config.experiment.target_cpc).items():
        best_score = -np.inf
        best_policy: BidPolicy | None = None
        for candidate_index, candidate in enumerate(candidates):
            result = _evaluate(
                validation_rows,
                validation_stats,
                {family: candidate},
                config,
                traffic,
            )
            score = float(result[config.selection.primary_metric].mean())
            audit.append(
                {
                    "family": family,
                    "candidate": candidate_index,
                    "parameters": candidate.parameters(),
                    "validation_score": score,
                }
            )
            if score > best_score:
                best_score, best_policy = score, candidate
        if best_policy is None:
            raise RuntimeError(f"No candidate was evaluated for {family}")
        selected[family] = best_policy
    return selected, audit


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
    )
    if splits["validation"].empty or splits["test"].empty:
        raise ValueError("The filtered data did not produce validation and test campaigns")

    output_dir.mkdir(parents=True, exist_ok=True)
    traffic_weights = store.learn_traffic_weights(splits["train"]["campaign_id"])
    traffic = TrafficPlan(traffic_weights)
    validation_stats = store.load_stats(splits["validation"]["campaign_id"])
    selected, tuning_audit = _tune(splits["validation"], validation_stats, config, traffic)
    del validation_stats

    test_stats = store.load_stats(splits["test"]["campaign_id"])
    campaign_results = _evaluate(splits["test"], test_stats, selected, config, traffic)
    summary = aggregate_metrics(
        campaign_results, config.experiment.bootstrap_samples, config.experiment.seed
    )

    campaign_path = output_dir / "campaign_metrics.csv"
    summary_path = output_dir / "summary_metrics.csv"
    campaign_results.to_csv(campaign_path, index=False)
    summary.to_csv(summary_path, index=False)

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
        "split": split_manifest(splits, config.experiment.seed),
        "selected_policies": {name: policy.parameters() for name, policy in selected.items()},
        "traffic_prior": {
            "source": "AuctionCount on training campaigns only",
            "hour_of_week_weights": traffic.weights.tolist(),
        },
        "tuning_audit": tuning_audit,
        "result_scope": (
            "Frozen test split only; validation scores are not mixed into reported metrics."
        ),
    }
    manifest_path = output_dir / "experiment_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, default=str) + "\n", encoding="utf-8")
    return {
        "campaign_metrics": campaign_path,
        "summary_metrics": summary_path,
        "manifest": manifest_path,
    }
