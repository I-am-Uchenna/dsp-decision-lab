from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import numpy as np

from .domain import BidContext, Campaign

LOG_1P2 = math.log(1.2)


def price_to_bin(price: float) -> int:
    if price <= 0:
        return -1000
    return int(np.round(math.log(price) / LOG_1P2))


def bin_to_price(value: float) -> float:
    return float(1.2**value)


class BidPolicy(ABC):
    name = "policy"

    def reset(self, campaign: Campaign) -> None:
        del campaign

    @abstractmethod
    def bid(self, context: BidContext) -> float:
        raise NotImplementedError

    def parameters(self) -> dict[str, Any]:
        return {
            key: value
            for key, value in vars(self).items()
            if isinstance(value, (str, int, float, bool, type(None)))
        }


@dataclass
class FixedFractionPolicy(BidPolicy):
    fraction: float = 0.30
    name = "fixed_fraction"

    def bid(self, context: BidContext) -> float:
        return max(0.0, context.campaign.budget * self.fraction)


@dataclass
class AdaptiveLinearPolicy(BidPolicy):
    cold_start_fraction: float = 0.30
    gain: float = 6.0
    max_bin_step: float = 3.0
    name = "adaptive_linear"

    def bid(self, context: BidContext) -> float:
        if context.step == 0 or context.previous_bid <= 0:
            return context.campaign.budget * self.cold_start_fraction
        target_spend = context.campaign.budget * context.target_cumulative_fraction
        error = (target_spend - context.cumulative_spend) / context.campaign.budget
        delta = float(np.clip(self.gain * error, -self.max_bin_step, self.max_bin_step))
        return bin_to_price(price_to_bin(context.previous_bid) + delta)


@dataclass
class TrafficAwarePIDPolicy(BidPolicy):
    cold_start_fraction: float = 0.30
    kp: float = 10.0
    ki: float = 0.35
    kd: float = 2.0
    max_bin_step: float = 4.0
    name = "traffic_aware_pid"

    def reset(self, campaign: Campaign) -> None:
        del campaign
        self._integral = 0.0
        self._previous_error = 0.0

    def bid(self, context: BidContext) -> float:
        if context.step == 0 or context.previous_bid <= 0:
            return context.campaign.budget * self.cold_start_fraction
        target_spend = context.campaign.budget * context.target_cumulative_fraction
        error = (target_spend - context.cumulative_spend) / context.campaign.budget
        self._integral = float(np.clip(self._integral + error, -2.0, 2.0))
        derivative = error - self._previous_error
        self._previous_error = error
        delta = self.kp * error + self.ki * self._integral + self.kd * derivative
        delta = float(np.clip(delta, -self.max_bin_step, self.max_bin_step))
        return bin_to_price(price_to_bin(context.previous_bid) + delta)


@dataclass
class ConstraintSafePolicy(BidPolicy):
    """Budget-pacing PID with a learned CPC dual and uncertainty guardrail."""

    target_cpc: float = 100.0
    cold_start_fraction: float = 0.30
    kp: float = 11.0
    ki: float = 0.40
    kd: float = 2.0
    dual_lr: float = 0.10
    risk_aversion: float = 0.50
    max_bin_step: float = 4.0
    urgency_gain: float = 0.75
    name = "constraint_safe"

    def reset(self, campaign: Campaign) -> None:
        del campaign
        self._integral = 0.0
        self._previous_error = 0.0
        self._cpc_dual = 0.0

    def bid(self, context: BidContext) -> float:
        if context.step == 0 or context.previous_bid <= 0:
            raw_bid = context.campaign.budget * self.cold_start_fraction
        else:
            target_spend = context.campaign.budget * context.target_cumulative_fraction
            error = (target_spend - context.cumulative_spend) / context.campaign.budget
            self._integral = float(np.clip(self._integral + error, -2.0, 2.0))
            derivative = error - self._previous_error
            self._previous_error = error

            if context.cumulative_clicks > 0:
                observed_cpc = context.cumulative_spend / context.cumulative_clicks
                violation = observed_cpc / self.target_cpc - 1.0
                self._cpc_dual = max(0.0, self._cpc_dual + self.dual_lr * violation)

            # Beta(1,1) posterior on click-through probability. The relative
            # posterior standard deviation is high only while evidence is sparse.
            views = max(context.cumulative_visibility, context.cumulative_clicks)
            alpha = 1.0 + context.cumulative_clicks
            beta = 1.0 + max(0.0, views - context.cumulative_clicks)
            mean = alpha / (alpha + beta)
            variance = alpha * beta / ((alpha + beta) ** 2 * (alpha + beta + 1.0))
            relative_uncertainty = min(2.0, math.sqrt(variance) / max(mean, 1e-12))

            remaining_fraction = max(
                1.0 - context.target_cumulative_fraction,
                1.0 / context.campaign.total_steps,
            )
            urgency = 1.0 + self.urgency_gain * max(0.0, error) / remaining_fraction
            delta = (
                self.kp * error * urgency
                + self.ki * self._integral
                + self.kd * derivative
                - self._cpc_dual
                - self.risk_aversion * relative_uncertainty
            )
            delta = float(np.clip(delta, -self.max_bin_step, self.max_bin_step))
            raw_bid = bin_to_price(price_to_bin(context.previous_bid) + delta)

        # Budget safety belongs at the spend boundary, where the simulator clips
        # realized cost to remaining balance. A bid-to-balance cap is invalid in
        # BAT FPA because it can make high price bins unreachable late in flight.
        return max(0.0, float(raw_bid))


def policy_grid(target_cpc: float) -> dict[str, list[BidPolicy]]:
    return {
        "fixed_fraction": [FixedFractionPolicy(fraction=value) for value in (0.15, 0.25, 0.35)],
        "adaptive_linear": [AdaptiveLinearPolicy(gain=value) for value in (4.0, 7.0, 10.0)],
        "traffic_aware_pid": [
            TrafficAwarePIDPolicy(kp=8.0, ki=0.25, kd=1.5),
            TrafficAwarePIDPolicy(kp=11.0, ki=0.40, kd=2.0),
            TrafficAwarePIDPolicy(kp=14.0, ki=0.55, kd=2.5),
        ],
        "constraint_safe": [
            ConstraintSafePolicy(target_cpc=target_cpc, dual_lr=dual_lr, risk_aversion=risk)
            for dual_lr, risk in ((0.05, 0.00), (0.10, 0.10), (0.20, 0.25))
        ],
    }
