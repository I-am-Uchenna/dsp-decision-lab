import pandas as pd
import pytest

from dsp_decision_lab.adapters import (
    AuctionNetColumns,
    MACColumns,
    normalize_auctionnet,
    normalize_mac_values,
)


def test_auctionnet_adapter_enforces_mechanism_and_canonical_schema() -> None:
    source = pd.DataFrame(
        {
            "rid": ["r1"],
            "agent": [7],
            "time": [123],
            "b": [2.0],
            "cost": [1.0],
            "imp": [1],
            "clk": [1],
            "conv": [0],
            "value": [0.0],
            "budget": [10.0],
        }
    )
    columns = AuctionNetColumns("rid", "agent", "time", "b", "cost", "imp", "clk", "conv")
    result = normalize_auctionnet(source, columns, mechanism="GSP")
    assert result.iloc[0]["mechanism"] == "GSP"
    assert result.iloc[0]["request_id"] == "r1"


def test_auctionnet_adapter_rejects_impossible_clicks() -> None:
    source = pd.DataFrame(
        {
            "request_id": ["r1"],
            "agent_id": [1],
            "timestamp": [1],
            "bid": [1],
            "cost": [1],
            "impression": [0],
            "click": [1],
            "conversion": [0],
            "value": [0],
            "budget": [1],
        }
    )
    with pytest.raises(ValueError, match="clicks cannot exceed"):
        normalize_auctionnet(source)


def test_auctionnet_adapter_rejects_cost_above_bid() -> None:
    source = pd.DataFrame(
        {
            "request_id": ["r1"],
            "agent_id": [1],
            "timestamp": [1],
            "bid": [1],
            "cost": [2],
            "impression": [1],
            "click": [0],
            "conversion": [0],
            "value": [0],
            "budget": [2],
        }
    )
    with pytest.raises(ValueError, match="cost cannot exceed"):
        normalize_auctionnet(source)


def test_mac_adapter_supports_explicit_column_mapping() -> None:
    source = pd.DataFrame({"e": [1], "r": [2], "t": [3], "y": [1], "v": [5.0], "d": [60]})
    result = normalize_mac_values(source, MACColumns("e", "r", "t", "y", "v", "d"))
    assert result.iloc[0]["attributed_value"] == 5.0


@pytest.mark.parametrize("adapter", [normalize_auctionnet, normalize_mac_values])
def test_adapters_reject_non_finite_numeric_values(adapter) -> None:
    if adapter is normalize_auctionnet:
        source = pd.DataFrame(
            {
                "request_id": ["r1"],
                "agent_id": [1],
                "timestamp": [1],
                "bid": [float("nan")],
                "cost": [0],
                "impression": [0],
                "click": [0],
                "conversion": [0],
                "value": [0],
                "budget": [1],
            }
        )
    else:
        source = pd.DataFrame(
            {
                "event_id": [1],
                "request_id": [2],
                "timestamp": [3],
                "conversion": [1],
                "attributed_value": [float("inf")],
                "delay_seconds": [60],
            }
        )
    with pytest.raises(ValueError, match="must be finite"):
        adapter(source)
