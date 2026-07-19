# Reproducibility protocol

## Environment

Python 3.11 or 3.12 is supported. CI installs `requirements.lock`, installs the repository editable without resolving new dependencies, runs Ruff, enforces at least 85% branch coverage, and builds the package. A separate pinned CodeQL workflow performs security analysis.

`requirements.lock` records the exact Python 3.12 environment used for the tracked reference run and a conditional NumPy pin for supported Python 3.11 CI. Install it before the editable package when exact-version replication is required.

## End-to-end run

```bash
python -m venv .venv
python -m pip install -r requirements.lock
python -m pip install -e . --no-deps
dsp-lab --config configs/bat_fpa.toml download
dsp-lab --config configs/bat_fpa.toml prepare
dsp-lab --config configs/bat_fpa.toml benchmark --output work/results
dsp-lab --config configs/bat_fpa.toml report --results work/results --output reports
```

The download manifest contains source URLs, expected/observed byte lengths, and SHA-256 hashes. The experiment manifest contains the split campaign and item IDs, training-only traffic priors, selection gates, every validation candidate, selected hyperparameters, environment, runtime information, and frozen configuration. The v0.2.0 full-data experiment took about 230 seconds on the recorded Windows/Python environment; this is descriptive, not a cross-machine performance guarantee.

Tracked report artifacts are generated only from the final frozen-test run: Markdown narrative, campaign and summary metrics, subgroup metrics, paired comparisons, manifest, and figures. Raw data and scratch outputs are never committed.
