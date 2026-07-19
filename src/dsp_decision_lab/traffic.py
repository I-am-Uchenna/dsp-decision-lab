from __future__ import annotations

import numpy as np

from .domain import Campaign


class TrafficPlan:
    """Causal global/region pacing priors fitted only on training campaigns."""

    def __init__(
        self,
        hour_of_week_weights: np.ndarray | None = None,
        region_weights: dict[int, np.ndarray] | None = None,
    ):
        weights = (
            np.ones(168, dtype=float) if hour_of_week_weights is None else hour_of_week_weights
        )
        if weights.shape != (168,) or np.any(weights < 0) or not np.isfinite(weights).all():
            raise ValueError("hour_of_week_weights must be 168 finite non-negative values")
        self.weights = weights / max(float(weights.sum()), 1e-12)
        self.region_weights: dict[int, np.ndarray] = {}
        for region, values in (region_weights or {}).items():
            candidate = np.asarray(values, dtype=float)
            if (
                candidate.shape != (168,)
                or np.any(candidate < 0)
                or not np.isfinite(candidate).all()
            ):
                raise ValueError(f"invalid traffic profile for region {region}")
            self.region_weights[int(region)] = candidate / max(float(candidate.sum()), 1e-12)

    def cumulative_targets(self, campaign: Campaign) -> np.ndarray:
        timestamps = campaign.aligned_start + np.arange(campaign.total_steps) * 3600
        # Unix epoch began on a Thursday; map timestamps to Monday=0.
        weekday = ((timestamps // 86400 + 3) % 7).astype(int)
        hour = ((timestamps // 3600) % 24).astype(int)
        weights = self.region_weights.get(campaign.region_id, self.weights)
        local = weights[weekday * 24 + hour]
        if float(local.sum()) <= 0:
            local = np.ones_like(local)
        return np.cumsum(local / local.sum())
