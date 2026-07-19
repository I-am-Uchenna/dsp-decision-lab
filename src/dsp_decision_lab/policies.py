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
class FixedBidPolicy(BidPolicy):
    value: float
    name = "fixed_bid"

    def bid(self, context: BidContext) -> float:
        del context
        return max(0.0, self.value)


@dataclass
class AdaptiveLinearPolicy(BidPolicy):
    cold_start_fraction: float = 0.30
    factor: float = 2.5
    max_bin_step: float = 5.0
    name = "adaptive_linear"

    def reset(self, campaign: Campaign) -> None:
        self._previous_balance = campaign.budget
        self._previous_traffic = 0.0

    def bid(self, context: BidContext) -> float:
        if context.step == 0 or context.previous_bid <= 0:
            return context.campaign.budget * self.cold_start_fraction
        current_traffic = max(self._previous_traffic, context.target_cumulative_fraction)
        traffic_delta = current_traffic - self._previous_traffic
        if traffic_delta <= 1e-12:
            return context.previous_bid
        balance = context.balance / context.campaign.budget
        previous_balance = self._previous_balance / context.campaign.budget
        slope = (balance - previous_balance) / traffic_delta
        projected_end_balance = balance + slope * max(0.0, 1.0 - current_traffic)
        previous_bin = price_to_bin(context.previous_bid)
        correction = float(
            np.clip(
                projected_end_balance * self.factor,
                -self.max_bin_step,
                self.max_bin_step,
            )
        )
        self._previous_balance = context.balance
        self._previous_traffic = current_traffic
        return bin_to_price(previous_bin + correction)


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
                violation = observed_cpc / context.campaign.target_cpc - 1.0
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


@dataclass
class TwoStageGuardedPolicy(BidPolicy):
    """Conservative first-half pacing followed by constraint-aware catch-up."""

    switch_fraction: float = 0.50
    early_factor: float = 1.5
    late_dual_lr: float = 0.10
    late_risk_aversion: float = 0.10
    late_urgency_gain: float = 1.25
    cpc_guard_strength: float = 4.0
    name = "two_stage_guarded"

    def reset(self, campaign: Campaign) -> None:
        self._early = AdaptiveLinearPolicy(factor=self.early_factor)
        self._late = ConstraintSafePolicy(
            dual_lr=self.late_dual_lr,
            risk_aversion=self.late_risk_aversion,
            urgency_gain=self.late_urgency_gain,
        )
        self._early.reset(campaign)
        self._late.reset(campaign)

    def bid(self, context: BidContext) -> float:
        if context.target_cumulative_fraction <= self.switch_fraction:
            return self._early.bid(context)
        bid = self._late.bid(context)
        if context.cumulative_clicks > 0:
            cpc_ratio = (
                context.cumulative_spend / context.cumulative_clicks / context.campaign.target_cpc
            )
            if cpc_ratio > 1.0:
                correction = min(8.0, self.cpc_guard_strength * (cpc_ratio - 1.0))
                bid = bin_to_price(price_to_bin(bid) - correction)
        return bid


def policy_grid() -> dict[str, list[BidPolicy]]:
    return {
        "fixed_fraction": [FixedFractionPolicy(fraction=value) for value in (0.15, 0.25, 0.35)],
        "adaptive_linear": [AdaptiveLinearPolicy(factor=value) for value in (1.5, 2.5, 4.0)],
        "traffic_aware_pid": [
            TrafficAwarePIDPolicy(kp=8.0, ki=0.25, kd=1.5),
            TrafficAwarePIDPolicy(kp=11.0, ki=0.40, kd=2.0),
            TrafficAwarePIDPolicy(kp=14.0, ki=0.55, kd=2.5),
        ],
        "constraint_safe": [
            ConstraintSafePolicy(dual_lr=dual_lr, risk_aversion=risk)
            for dual_lr, risk in ((0.05, 0.00), (0.10, 0.10), (0.20, 0.25))
        ],
        "constraint_no_dual": [ConstraintSafePolicy(dual_lr=0.0, risk_aversion=0.10)],
        "constraint_no_risk": [ConstraintSafePolicy(dual_lr=0.10, risk_aversion=0.0)],
        "constraint_no_urgency": [
            ConstraintSafePolicy(dual_lr=0.10, risk_aversion=0.10, urgency_gain=0.0)
        ],
        "two_stage_guarded": [
            TwoStageGuardedPolicy(switch_fraction=switch, cpc_guard_strength=guard)
            for switch, guard in (
                (0.50, 2.0),
                (0.55, 4.0),
                (0.60, 4.0),
                (0.60, 6.0),
                (0.65, 8.0),
                (0.65, 10.0),
                (0.70, 12.0),
                (0.70, 14.0),
                (0.72, 16.0),
            )
        ],
    }
