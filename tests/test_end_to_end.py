from pathlib import Path

import pandas as pd

from dsp_decision_lab.config import DataConfig, ExperimentConfig, LabConfig, SelectionConfig
from dsp_decision_lab.data import prepare_bat, split_name
from dsp_decision_lab.experiment import run_experiment
from dsp_decision_lab.reporting import create_report


def _write_synthetic_bat(raw: Path, seed: int) -> None:
    raw.mkdir(parents=True)
    selected: dict[str, list[int]] = {"train": [], "validation": [], "test": []}
    item_id = 1
    while min(map(len, selected.values())) < 3:
        name = split_name(item_id, seed)
        if len(selected[name]) < 3:
            selected[name].append(item_id)
        item_id += 1

    campaign_rows = []
    stats_rows = []
    campaign_id = 1_000
    for group in selected.values():
        for item in group:
            campaign_rows.append(
                {
                    "campaign_id": campaign_id,
                    "loc_id": item % 3,
                    "item_id": item,
                    "campaign_start_date": "1970-01-01",
                    "campaign_start": 0,
                    "campaign_end": 2 * 3600,
                    "auction_budget": 100.0,
                    "microcat_ext": item % 4,
                    "logical_category": float(item % 2),
                    "region_id": item % 3,
                    "campaign_end_date": "1970-01-01",
                }
            )
            for period in (0, 3600):
                for price_bin in (1.0, 2.0, 3.0):
                    stats_rows.append(
                        {
                            "campaign_id": campaign_id,
                            "period": period,
                            "item_id": item,
                            "contact_price_bin": price_bin,
                            "AuctionVisibilitySurplus": 10.0,
                            "AuctionClicksSurplus": 1.0,
                            "AuctionContactsSurplus": 0.5,
                            "AuctionWinBidSurplus": 1.0,
                            "AuctionCount": 20,
                        }
                    )
            campaign_id += 1
    pd.DataFrame(campaign_rows).to_csv(raw / "campaigns.csv", index=False)
    pd.DataFrame(stats_rows).to_csv(raw / "stats.csv", index=False)


def test_real_pipeline_contract_from_csv_to_report(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    processed = tmp_path / "processed"
    results = tmp_path / "results"
    reports = tmp_path / "reports"
    seed = 17
    _write_synthetic_bat(raw, seed)
    summary = prepare_bat(raw, processed)
    assert summary["invalid_stats_rows"] == 0

    config = LabConfig(
        data=DataConfig(raw, processed, "FPA"),
        experiment=ExperimentConfig(
            seed=seed,
            target_cpc=20.0,
            train_campaigns=2,
            validation_campaigns=2,
            test_campaigns=2,
            min_hours=1,
            max_hours=3,
            bootstrap_samples=20,
            split_group="item_id",
            traffic_region_min_campaigns=1,
        ),
        selection=SelectionConfig(),
    )
    paths = run_experiment(config, results)
    assert set(paths) == {
        "campaign_metrics",
        "summary_metrics",
        "subgroup_metrics",
        "manifest",
    }
    report = create_report(results, reports)
    assert report.exists()
    assert "group-disjoint" in report.read_text(encoding="utf-8")
    metrics = pd.read_csv(results / "campaign_metrics.csv")
    assert "hindsight_static" in set(metrics["policy"])
    assert metrics.groupby("policy")["campaign_id"].nunique().eq(2).all()
