from dsp_decision_lab.domain import BidContext, Campaign
from dsp_decision_lab.policies import ConstraintSafePolicy, bin_to_price, price_to_bin


def campaign() -> Campaign:
    return Campaign(1, 2, 3, 4, 1.0, 5, 0, 24 * 3600, 100.0, 100.0)


def context(step: int, balance: float = 100.0) -> BidContext:
    return BidContext(
        campaign(), step, step * 3600, balance, 0.0, 0.0, 0.0, 10.0, 0.0, 0.0, (step + 1) / 24
    )


def test_price_bin_round_trip() -> None:
    for value in range(-5, 50):
        assert price_to_bin(bin_to_price(value)) == value


def test_constraint_safe_policy_produces_a_finite_non_negative_bid() -> None:
    policy = ConstraintSafePolicy()
    policy.reset(campaign())
    bid = policy.bid(context(0, balance=40.0))
    assert 0.0 <= bid < 1e12
