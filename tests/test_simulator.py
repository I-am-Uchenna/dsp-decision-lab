import pandas as pd
import pytest

from dsp_decision_lab.domain import BidContext, Campaign
from dsp_decision_lab.policies import BidPolicy
from dsp_decision_lab.simulator import (
    index_campaign_stats,
    simulate_indexed_step,
    simulate_step,
)
from dsp_decision_lab.simulator import (
    simulate_campaign as run_campaign,
)
from dsp_decision_lab.traffic import TrafficPlan


def stats() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "contact_price_bin": [1, 2, 3],
            "AuctionWinBidSurplus": [3.0, 4.0, 5.0],
            "AuctionVisibilitySurplus": [10.0, 20.0, 30.0],
            "AuctionClicksSurplus": [1.0, 2.0, 3.0],
            "AuctionContactsSurplus": [0.5, 1.0, 2.0],
        }
    )


def test_fpa_spend_uses_contacts_times_bid() -> None:
    result = simulate_step(stats(), bid=1.2**2, auction_type="FPA")
    assert result.contacts == pytest.approx(1.5)
    assert result.spend == pytest.approx(1.5 * 1.2**2)
    assert result.clicks == pytest.approx(3.0)


def test_vcg_spend_uses_winning_bid_surplus() -> None:
    result = simulate_step(stats(), bid=1.2**2, auction_type="VCG")
    assert result.spend == pytest.approx(7.0)


@pytest.mark.parametrize("auction_type", ["FPA", "VCG"])
def test_indexed_simulator_matches_reference(auction_type: str) -> None:
    campaign = Campaign(1, 2, 3, 4, 1.0, 5, 0, 3600, 100.0)
    frame = stats().assign(period=0)
    window = index_campaign_stats(frame, campaign)[0]
    for bid in (0.0, 1.0, 1.2, 1.2**2, 1.2**4, 100.0):
        reference = simulate_step(frame, bid, auction_type)
        indexed = simulate_indexed_step(window, bid, auction_type)
        assert indexed == pytest.approx(reference)


class RecordingPolicy(BidPolicy):
    name = "recording"

    def reset(self, campaign: Campaign) -> None:
        self.contexts: list[BidContext] = []

    def bid(self, context: BidContext) -> float:
        self.contexts.append(context)
        return 100.0


def test_campaign_clips_realized_spend_and_exposes_only_prior_state() -> None:
    campaign = Campaign(1, 2, 3, 4, 1.0, 5, 0, 2 * 3600, 10.0)
    hourly = pd.concat([stats().assign(period=0), stats().assign(period=3600)], ignore_index=True)
    policy = RecordingPolicy()
    history = run_campaign(campaign, hourly, policy, TrafficPlan(), auction_type="FPA")
    assert len(history) == 2
    assert history["spend"].sum() == pytest.approx(campaign.budget)
    assert history.iloc[-1]["balance"] == 0.0
    assert policy.contexts[0].cumulative_spend == 0.0
    assert policy.contexts[1].cumulative_spend == pytest.approx(campaign.budget)
