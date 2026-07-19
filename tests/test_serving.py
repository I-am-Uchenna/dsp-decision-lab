import math

import pytest

from dsp_decision_lab.domain import Campaign
from dsp_decision_lab.loadtest import run_shadow_load_test
from dsp_decision_lab.policies import BidPolicy, FixedBidPolicy
from dsp_decision_lab.serving import SafetyLimits, ShadowDecisionEngine, ShadowRequest


def request(balance: float = 100.0) -> ShadowRequest:
    campaign = Campaign(1, 2, 3, 4, 1.0, 5, 0, 3600, 100.0, fixed_target_cpc=20.0)
    return ShadowRequest("r1", campaign, 0, 0, balance, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)


def test_shadow_engine_caps_bids_and_never_executes() -> None:
    engine = ShadowDecisionEngine(FixedBidPolicy(50.0), SafetyLimits(maximum_bid=10.0))
    decision = engine.decide(request())
    assert decision.shadow_only
    assert not decision.accepted
    assert decision.bid == 10.0
    assert decision.reasons == ("bid_cap",)


def test_shadow_load_test_reports_tail_latency() -> None:
    engine = ShadowDecisionEngine(FixedBidPolicy(1.0), SafetyLimits(maximum_bid=10.0))
    result = run_shadow_load_test(engine, request(), decisions=50)
    assert result["decisions"] == 50
    assert result["latency_p99_us"] >= result["latency_p50_us"]


class NonFinitePolicy(BidPolicy):
    def bid(self, context) -> float:
        del context
        return math.inf


class BrokenPolicy(BidPolicy):
    def bid(self, context) -> float:
        del context
        raise RuntimeError("failure")


def test_shadow_engine_fails_closed_on_bad_policy_output() -> None:
    limits = SafetyLimits(maximum_bid=10.0)
    non_finite = ShadowDecisionEngine(NonFinitePolicy(), limits).decide(request())
    broken = ShadowDecisionEngine(BrokenPolicy(), limits).decide(request())
    assert (non_finite.bid, non_finite.accepted, non_finite.reasons) == (
        0.0,
        False,
        ("non_finite_bid",),
    )
    assert (broken.bid, broken.accepted, broken.reasons) == (0.0, False, ("policy_error",))


def test_shadow_engine_rejects_non_finite_request() -> None:
    engine = ShadowDecisionEngine(FixedBidPolicy(1.0), SafetyLimits(maximum_bid=10.0))
    invalid = request(balance=math.nan)
    decision = engine.decide(invalid)
    assert not decision.accepted
    assert decision.reasons == ("invalid_request",)


@pytest.mark.parametrize("maximum_bid", [-1.0, math.inf])
def test_safety_limits_reject_invalid_configuration(maximum_bid: float) -> None:
    with pytest.raises(ValueError, match="safety limits"):
        SafetyLimits(maximum_bid=maximum_bid)
