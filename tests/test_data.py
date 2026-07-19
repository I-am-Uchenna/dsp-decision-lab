import hashlib
import io
import urllib.error

import pandas as pd
import pytest

import dsp_decision_lab.data as data_module
from dsp_decision_lab.data import download_bat, split_manifest, split_name, stable_bucket


class FakeResponse:
    def __init__(self, payload: bytes, status: int = 200):
        self._stream = io.BytesIO(payload)
        self.status = status

    def read(self, size: int = -1) -> bytes:
        return self._stream.read(size)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_campaign_split_is_stable_and_disjoint() -> None:
    campaign_ids = range(1, 10_000)
    first = {value: split_name(value, 42) for value in campaign_ids}
    second = {value: split_name(value, 42) for value in reversed(list(campaign_ids))}
    assert first == second
    assert set(first.values()) == {"train", "validation", "test"}


def test_stable_bucket_is_bounded() -> None:
    assert 0.0 <= stable_bucket(12345, 99) <= 1.0


def test_split_manifest_records_group_membership() -> None:
    frames = {
        "train": pd.DataFrame({"campaign_id": [1, 2], "item_id": [10, 10]}),
        "validation": pd.DataFrame({"campaign_id": [3], "item_id": [20]}),
        "test": pd.DataFrame({"campaign_id": [4], "item_id": [30]}),
    }
    manifest = split_manifest(frames, 42, "item_id")
    assert manifest["groups"] == {"train": [10], "validation": [20], "test": [30]}


def test_download_resumes_retries_and_verifies_hash(tmp_path, monkeypatch) -> None:
    payload = b"abcdef"
    expected_hash = hashlib.sha256(payload).hexdigest()
    monkeypatch.setattr(
        data_module,
        "BAT_FILES",
        {"tiny.csv": {"bytes": len(payload), "sha256": expected_hash}},
    )
    monkeypatch.setattr(data_module.time, "sleep", lambda _: None)
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "tiny.csv.part").write_bytes(b"abc")
    requests = []

    def urlopen(request, timeout):
        del timeout
        requests.append(request)
        if len(requests) == 1:
            raise urllib.error.URLError("transient")
        return FakeResponse(b"def", status=206)

    monkeypatch.setattr(data_module.urllib.request, "urlopen", urlopen)
    manifest = download_bat(raw)
    assert requests[-1].get_header("Range") == "bytes=3-"
    assert (raw / "tiny.csv").read_bytes() == payload
    assert manifest["tiny.csv"]["sha256"] == expected_hash


def test_download_does_not_publish_bad_checksum(tmp_path, monkeypatch) -> None:
    payload = b"abcdef"
    monkeypatch.setattr(
        data_module,
        "BAT_FILES",
        {"tiny.csv": {"bytes": len(payload), "sha256": "0" * 64}},
    )
    monkeypatch.setattr(
        data_module.urllib.request,
        "urlopen",
        lambda request, timeout: FakeResponse(payload),
    )
    with pytest.raises(ValueError, match="partial tiny.csv failed SHA-256"):
        download_bat(tmp_path)
    assert not (tmp_path / "tiny.csv").exists()
