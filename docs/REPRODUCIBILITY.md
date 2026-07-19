# Reproducibility protocol

## Environment

Python 3.11 or 3.12 is supported. The CI pipeline installs the package from `pyproject.toml`, runs static checks, and executes synthetic unit tests without downloading BAT.

`requirements.lock` records the exact Python 3.12 environment used for the tracked reference run. Install it before the editable package when exact-version replication is required.

## End-to-end run

```bash
python -m venv .venv
python -m pip install -e ".[dev]"
dsp-lab --config configs/bat_fpa.toml download
dsp-lab --config configs/bat_fpa.toml prepare
dsp-lab --config configs/bat_fpa.toml benchmark --output work/results
dsp-lab --config configs/bat_fpa.toml report --results work/results --output reports
```

The download manifest contains source URLs, byte lengths, and SHA-256 hashes. The experiment manifest contains the split campaign IDs, training-only traffic prior, selected hyperparameters, every validation score, runtime information, and the frozen configuration. Curated report artifacts may be committed; raw data and scratch outputs may not.
