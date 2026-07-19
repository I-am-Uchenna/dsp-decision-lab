# DSP Decision Lab

A reproducible research system for budget-constrained demand-side-platform bidding on the public BAT first-price-auction benchmark.

This project answers a narrow, operational question: **can a bidder improve campaign value without silently sacrificing delivery, CPC control, historical support, or decision latency?** It evaluates that trade-off campaign by campaign, selects hyperparameters only on validation data, and reports uncertainty on a frozen test split.

## What is implemented

- faithful BAT FPA replay semantics with hourly budget clipping;
- deterministic campaign-level train/validation/test splits;
- fixed-fraction, adaptive-linear, and traffic-aware PID baselines;
- an experimental constraint-safe controller combining pacing PID, an online CPC dual, uncertainty regularization, urgency correction, and a hard realized-spend guardrail;
- campaign-level bootstrap confidence intervals, support diagnostics, and policy-latency measurements;
- data provenance, validation, reproducible manifests, synthetic tests, and CI;
- explicit adapter contracts for AuctionNet trajectories and MAC/PyMAL conversion values.

## Results

The tracked reference run uses 256 training campaigns for the traffic prior, 48 validation campaigns for hyperparameter selection, and 128 frozen test campaigns.

| Policy | Mean clicks | Budget utilization | Pacing RMSE | Quick-spend rate |
|---|---:|---:|---:|---:|
| Adaptive linear | **17.95** | **97.0%** | 0.220 | **7.0%** |
| Constraint-safe | 16.79 | 93.1% | **0.185** | 27.3% |
| Traffic-aware PID | 17.16 | 94.9% | 0.187 | 26.6% |
| Fixed fraction | 15.55 | 30.2% | 0.451 | 6.2% |

The honest result is not that a more elaborate controller automatically wins. Adaptive linear has the best clicks/delivery result. Constraint-safe improves pacing RMSE versus adaptive linear by 0.0345, but loses 1.16 clicks per campaign in the paired analysis (95% CI: -2.55 to -0.08) and delivers less budget. Its result is therefore a diagnostic research finding, not a production recommendation. The fixed policy's low CPC is inseparable from severe underdelivery.

See [the full test-only report](reports/RESULTS.md), including bootstrap intervals, paired comparisons, selected hyperparameters, and limitations.

## Quick start

BAT/FPA requires approximately 1.33 GB of source data and additional space for the processed Parquet files.

```bash
python -m venv .venv
python -m pip install -e ".[dev]"
dsp-lab --config configs/bat_fpa.toml download
dsp-lab --config configs/bat_fpa.toml prepare
dsp-lab --config configs/bat_fpa.toml benchmark --output work/results
dsp-lab --config configs/bat_fpa.toml report --results work/results --output reports
```

## Research guarantees

- Policies receive no future outcomes.
- Campaigns never cross data splits.
- Hyperparameters are frozen before the test run.
- Confidence intervals resample campaigns, not correlated auction rows.
- Raw datasets are downloaded from the publisher and never committed.
- Offline replay is not presented as causal production evidence.

Read [methodology](docs/METHODOLOGY.md), [data contracts](docs/DATA.md), [reproducibility](docs/REPRODUCIBILITY.md), and [limitations](docs/LIMITATIONS.md) before interpreting results.

## Production path

The next gate is not a more elaborate offline model. It is an exchange-specific shadow deployment with calibrated value labels, request-level privacy controls, supply-path and fraud features, strict p99 latency/load tests, randomized experimentation, and automated budget/CPC kill switches.

## License

Code is MIT licensed. External datasets are not redistributed and retain their original terms.
