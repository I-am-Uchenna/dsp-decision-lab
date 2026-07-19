import pandas as pd

from dsp_decision_lab.domain import Campaign
from dsp_decision_lab.metrics import campaign_metrics


def test_metrics_use_full_campaign_and_detect_quick_spend() -> None:
    campaign = Campaign(1, 2, 3, 4, 1.0, 5, 0, 4 * 3600, 100.0)
    history = pd.DataFrame(
        {
            "spend": [90.0, 0.0, 0.0, 0.0],
            "clicks": [1.0, 0.0, 0.0, 0.0],
            "cumulative_spend": [90.0, 90.0, 90.0, 90.0],
            "target_cumulative_fraction": [0.25, 0.5, 0.75, 1.0],
            "support_violation": [False] * 4,
            "policy_latency_us": [1.0, 2.0, 3.0, 4.0],
        }
    )
    result = campaign_metrics(history, campaign)
    assert result["budget_utilization"] == 0.9
    assert result["quick_spend"] == 1.0
    assert result["cpc"] == 90.0
    assert result["target_cpc"] == 100.0
    assert result["profit_proxy"] == 10.0
