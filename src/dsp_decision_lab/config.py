from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DataConfig:
    raw_dir: Path
    processed_dir: Path
    auction_type: str = "FPA"


@dataclass(frozen=True)
class ExperimentConfig:
    seed: int = 20260719
    target_cpc: float = 100.0
    train_campaigns: int = 0
    validation_campaigns: int = 0
    test_campaigns: int = 0
    min_hours: int = 24
    max_hours: int = 336
    bootstrap_samples: int = 5000
    split_group: str = "item_id"
    traffic_region_min_campaigns: int = 8
    traffic_shrinkage: float = 20.0


@dataclass(frozen=True)
class SelectionConfig:
    min_budget_utilization: float = 0.90
    max_quick_spend_rate: float = 0.10
    max_mean_cpc_violation: float = 0.10


@dataclass(frozen=True)
class LabConfig:
    data: DataConfig
    experiment: ExperimentConfig
    selection: SelectionConfig


def load_config(path: str | Path) -> LabConfig:
    config_path = Path(path)
    raw = tomllib.loads(config_path.read_text(encoding="utf-8"))
    root = config_path.parent.parent.resolve()

    def resolve(value: str) -> Path:
        candidate = Path(value)
        return candidate if candidate.is_absolute() else root / candidate

    data = raw["data"]
    return LabConfig(
        data=DataConfig(
            raw_dir=resolve(data["raw_dir"]),
            processed_dir=resolve(data["processed_dir"]),
            auction_type=str(data.get("auction_type", "FPA")).upper(),
        ),
        experiment=ExperimentConfig(**raw.get("experiment", {})),
        selection=SelectionConfig(**raw.get("selection", {})),
    )
