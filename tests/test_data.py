from dsp_decision_lab.data import split_name, stable_bucket


def test_campaign_split_is_stable_and_disjoint() -> None:
    campaign_ids = range(1, 10_000)
    first = {value: split_name(value, 42) for value in campaign_ids}
    second = {value: split_name(value, 42) for value in reversed(list(campaign_ids))}
    assert first == second
    assert set(first.values()) == {"train", "validation", "test"}


def test_stable_bucket_is_bounded() -> None:
    assert 0.0 <= stable_bucket(12345, 99) <= 1.0
