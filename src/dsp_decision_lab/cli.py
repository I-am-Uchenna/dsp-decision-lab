from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import load_config
from .data import download_bat, prepare_bat
from .domain import Campaign
from .experiment import run_experiment
from .loadtest import run_shadow_load_test
from .policies import ConstraintSafePolicy
from .reporting import create_report
from .serving import SafetyLimits, ShadowDecisionEngine, ShadowRequest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dsp-lab", description="Reproducible BAT autobidding research pipeline"
    )
    parser.add_argument("--config", default="configs/bat_fpa.toml", help="TOML configuration")
    subparsers = parser.add_subparsers(dest="command", required=True)
    download = subparsers.add_parser("download", help="Download and verify BAT/FPA source files")
    download.add_argument("--force", action="store_true")
    subparsers.add_parser("prepare", help="Validate and convert BAT/FPA CSVs to Parquet")
    benchmark = subparsers.add_parser("benchmark", help="Tune on validation and evaluate on test")
    benchmark.add_argument("--output", default="work/results")
    report = subparsers.add_parser("report", help="Generate figures and Markdown from results")
    report.add_argument("--results", default="work/results")
    report.add_argument("--output", default="reports")
    load_test = subparsers.add_parser(
        "load-test", help="Exercise the shadow bidder without sending exchange bids"
    )
    load_test.add_argument("--decisions", type=int, default=10_000)
    load_test.add_argument("--workers", type=int, default=1)
    load_test.add_argument("--maximum-bid", type=float, default=1_000.0)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = load_config(args.config)
    if args.command == "download":
        result = download_bat(config.data.raw_dir, force=args.force)
    elif args.command == "prepare":
        result = prepare_bat(config.data.raw_dir, config.data.processed_dir)
    elif args.command == "benchmark":
        result = {
            key: str(value) for key, value in run_experiment(config, Path(args.output)).items()
        }
    elif args.command == "report":
        result = {"report": str(create_report(Path(args.results), Path(args.output)))}
    elif args.command == "load-test":
        campaign = Campaign(1, 1, 1, 1, 1.0, 1, 0, 24 * 3600, 1_000.0, fixed_target_cpc=100.0)
        request = ShadowRequest(
            "load-test",
            campaign,
            1,
            3600,
            campaign.budget,
            0.0,
            0.0,
            0.0,
            campaign.budget * 0.3,
            0.0,
            0.0,
            1.0 / campaign.total_steps,
        )
        engine = ShadowDecisionEngine(
            ConstraintSafePolicy(), SafetyLimits(maximum_bid=args.maximum_bid)
        )
        result = run_shadow_load_test(engine, request, args.decisions, args.workers)
    else:
        raise AssertionError(args.command)
    print(json.dumps(result, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
