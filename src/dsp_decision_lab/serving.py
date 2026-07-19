from __future__ import annotations

import math
from dataclasses import dataclass, field
from threading import RLock
from time import perf_counter_ns

from .domain import BidContext, Campaign
from .policies import BidPolicy


@dataclass(frozen=True)
class ShadowRequest:
    request_id: str
    campaign: Campaign
    step: int
    timestamp: int
    balance: float
    cumulative_spend: float
    cumulative_clicks: float
    cumulative_visibility: float
    previous_bid: float
    previous_spend: float
    previous_clicks: float
    target_cumulative_fraction: float


@dataclass(frozen=True)
class SafetyLimits:
    maximum_bid: float
    maximum_cpc_ratio: float = 1.25
    minimum_balance: float = 0.0

    def __post_init__(self) -> None:
        values = (self.maximum_bid, self.maximum_cpc_ratio, self.minimum_balance)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("safety limits must be finite")
        if self.maximum_bid < 0 or self.maximum_cpc_ratio <= 0 or self.minimum_balance < 0:
            raise ValueError("safety limits must be non-negative and CPC ratio must be positive")


@dataclass(frozen=True)
class ShadowDecision:
    request_id: str
    bid: float
    accepted: bool
    reasons: tuple[str, ...]
    latency_us: float
    shadow_only: bool = True


@dataclass
class SafetyMonitor:
    decisions: int = 0
    rejected: int = 0
    reasons: dict[str, int] = field(default_factory=dict)

    def observe(self, decision: ShadowDecision) -> None:
        self.decisions += 1
        if not decision.accepted:
            self.rejected += 1
        for reason in decision.reasons:
            self.reasons[reason] = self.reasons.get(reason, 0) + 1

    @property
    def rejection_rate(self) -> float:
        return self.rejected / max(self.decisions, 1)


class ShadowDecisionEngine:
    """Evaluates bids without sending them to an exchange."""

    def __init__(
        self, policy: BidPolicy, limits: SafetyLimits, monitor: SafetyMonitor | None = None
    ):
        self.policy = policy
        self.limits = limits
        self.monitor = monitor or SafetyMonitor()
        self._campaign_id: int | None = None
        self._lock = RLock()

    def decide(self, request: ShadowRequest) -> ShadowDecision:
        # Policies carry pacing state, so a single engine is serialized. Scale-out
        # deployments should shard campaigns across engines rather than share state.
        with self._lock:
            return self._decide_locked(request)

    def _decide_locked(self, request: ShadowRequest) -> ShadowDecision:
        context = BidContext(
            campaign=request.campaign,
            step=request.step,
            timestamp=request.timestamp,
            balance=request.balance,
            cumulative_spend=request.cumulative_spend,
            cumulative_clicks=request.cumulative_clicks,
            cumulative_visibility=request.cumulative_visibility,
            previous_bid=request.previous_bid,
            previous_spend=request.previous_spend,
            previous_clicks=request.previous_clicks,
            target_cumulative_fraction=request.target_cumulative_fraction,
        )
        started = perf_counter_ns()
        reasons: list[str] = []
        numeric_inputs = (
            request.balance,
            request.cumulative_spend,
            request.cumulative_clicks,
            request.cumulative_visibility,
            request.previous_bid,
            request.previous_spend,
            request.previous_clicks,
            request.target_cumulative_fraction,
        )
        invalid_request = (
            not all(math.isfinite(value) for value in numeric_inputs)
            or request.step < 0
            or request.balance < 0
            or request.cumulative_spend < 0
            or request.cumulative_clicks < 0
            or request.cumulative_visibility < 0
            or request.previous_bid < 0
            or request.previous_spend < 0
            or request.previous_clicks < 0
            or not 0.0 <= request.target_cumulative_fraction <= 1.0
        )
        if invalid_request:
            reasons.append("invalid_request")
            bid = 0.0
        else:
            try:
                if self._campaign_id != request.campaign.campaign_id:
                    self.policy.reset(request.campaign)
                    self._campaign_id = request.campaign.campaign_id
                raw_bid = float(self.policy.bid(context))
                if not math.isfinite(raw_bid):
                    reasons.append("non_finite_bid")
                    bid = 0.0
                else:
                    bid = max(0.0, raw_bid)
            except Exception:  # pragma: no cover - policy failures are implementation-specific
                reasons.append("policy_error")
                bid = 0.0
        if request.balance <= self.limits.minimum_balance:
            reasons.append("balance_floor")
        if bid > self.limits.maximum_bid:
            reasons.append("bid_cap")
        if request.cumulative_clicks > 0:
            cpc = request.cumulative_spend / request.cumulative_clicks
            if cpc > request.campaign.target_cpc * self.limits.maximum_cpc_ratio:
                reasons.append("cpc_guard")
        latency = (perf_counter_ns() - started) / 1_000.0
        decision = ShadowDecision(
            request_id=request.request_id,
            bid=max(0.0, min(bid, self.limits.maximum_bid)),
            accepted=not reasons,
            reasons=tuple(reasons),
            latency_us=latency,
        )
        self.monitor.observe(decision)
        return decision
