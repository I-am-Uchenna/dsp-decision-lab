from __future__ import annotations

import hashlib
import json
import urllib.request
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from .domain import Campaign

BAT_BASE_URL = "https://huggingface.co/datasets/AvitoTech/BAT/resolve/main/fpa"
BAT_FILES = {
    "campaigns.csv": 967_021,
    "stats.csv": 1_322_967_758,
}

CAMPAIGN_COLUMNS = {
    "campaign_id",
    "item_id",
    "loc_id",
    "region_id",
    "logical_category",
    "microcat_ext",
    "campaign_start",
    "campaign_end",
    "auction_budget",
}
STATS_COLUMNS = {
    "campaign_id",
    "period",
    "contact_price_bin",
    "AuctionVisibilitySurplus",
    "AuctionClicksSurplus",
    "AuctionContactsSurplus",
    "AuctionWinBidSurplus",
    "AuctionCount",
}


def sha256_file(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def download_bat(raw_dir: Path, force: bool = False) -> dict[str, dict[str, str | int]]:
    raw_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, dict[str, str | int]] = {}
    for name, expected_size in BAT_FILES.items():
        destination = raw_dir / name
        if force or not destination.exists() or destination.stat().st_size != expected_size:
            partial = destination.with_suffix(destination.suffix + ".part")
            request = urllib.request.Request(
                f"{BAT_BASE_URL}/{name}", headers={"User-Agent": "dsp-decision-lab/0.1"}
            )
            with urllib.request.urlopen(request) as response, partial.open("wb") as output:
                while chunk := response.read(8 * 1024 * 1024):
                    output.write(chunk)
            partial.replace(destination)
        size = destination.stat().st_size
        if size != expected_size:
            raise ValueError(f"{name} has {size:,} bytes; expected {expected_size:,}")
        manifest[name] = {
            "url": f"{BAT_BASE_URL}/{name}",
            "bytes": size,
            "sha256": sha256_file(destination),
        }
    (raw_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def _sql_path(path: Path) -> str:
    return str(path.resolve()).replace("'", "''").replace("\\", "/")


def validate_headers(raw_dir: Path) -> None:
    campaigns_header = set(pd.read_csv(raw_dir / "campaigns.csv", nrows=0).columns)
    stats_header = set(pd.read_csv(raw_dir / "stats.csv", nrows=0).columns)
    if missing := CAMPAIGN_COLUMNS - campaigns_header:
        raise ValueError(f"campaigns.csv is missing columns: {sorted(missing)}")
    if missing := STATS_COLUMNS - stats_header:
        raise ValueError(f"stats.csv is missing columns: {sorted(missing)}")


def prepare_bat(raw_dir: Path, processed_dir: Path) -> dict[str, int]:
    validate_headers(raw_dir)
    processed_dir.mkdir(parents=True, exist_ok=True)
    campaigns_csv = _sql_path(raw_dir / "campaigns.csv")
    stats_csv = _sql_path(raw_dir / "stats.csv")
    campaigns_parquet = _sql_path(processed_dir / "campaigns.parquet")
    stats_parquet = _sql_path(processed_dir / "stats.parquet")

    with duckdb.connect() as connection:
        connection.execute(
            f"""
            COPY (
                SELECT * FROM read_csv_auto('{campaigns_csv}', header=true, sample_size=-1)
                ORDER BY campaign_id
            ) TO '{campaigns_parquet}' (FORMAT PARQUET, COMPRESSION ZSTD)
            """
        )
        connection.execute(
            f"""
            COPY (
                SELECT * FROM read_csv_auto('{stats_csv}', header=true, sample_size=1000000)
                ORDER BY campaign_id, period, contact_price_bin
            ) TO '{stats_parquet}' (
                FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 100000
            )
            """
        )
        campaign_count = connection.execute(
            f"SELECT count(*) FROM read_parquet('{campaigns_parquet}')"
        ).fetchone()[0]
        stats_count = connection.execute(
            f"SELECT count(*) FROM read_parquet('{stats_parquet}')"
        ).fetchone()[0]
    summary = {"campaign_rows": int(campaign_count), "stats_rows": int(stats_count)}
    (processed_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return summary


def stable_bucket(campaign_id: int, seed: int) -> float:
    payload = f"{seed}:{campaign_id}".encode()
    value = int.from_bytes(hashlib.blake2b(payload, digest_size=8).digest(), "big")
    return value / (2**64 - 1)


def split_name(campaign_id: int, seed: int) -> str:
    bucket = stable_bucket(campaign_id, seed)
    if bucket < 0.60:
        return "train"
    if bucket < 0.80:
        return "validation"
    return "test"


@dataclass
class BatStore:
    processed_dir: Path

    @property
    def campaigns_path(self) -> Path:
        return self.processed_dir / "campaigns.parquet"

    @property
    def stats_path(self) -> Path:
        return self.processed_dir / "stats.parquet"

    def eligible_campaigns(self, min_hours: int, max_hours: int) -> pd.DataFrame:
        campaigns = _sql_path(self.campaigns_path)
        stats = _sql_path(self.stats_path)
        with duckdb.connect() as connection:
            return connection.execute(
                f"""
                SELECT c.*, s.stats_rows
                FROM read_parquet('{campaigns}') c
                INNER JOIN (
                    SELECT campaign_id, count(*) AS stats_rows
                    FROM read_parquet('{stats}')
                    GROUP BY campaign_id
                ) s USING (campaign_id)
                WHERE c.auction_budget > 0
                  AND (c.campaign_end - c.campaign_start) / 3600.0
                      BETWEEN ? AND ?
                ORDER BY c.campaign_id
                """,
                [min_hours, max_hours],
            ).df()

    def split_campaigns(
        self, seed: int, min_hours: int, max_hours: int, limits: dict[str, int]
    ) -> dict[str, pd.DataFrame]:
        campaigns = self.eligible_campaigns(min_hours, max_hours).copy()
        campaigns["split"] = campaigns["campaign_id"].map(
            lambda value: split_name(int(value), seed)
        )
        campaigns["split_order"] = campaigns["campaign_id"].map(
            lambda value: stable_bucket(int(value), seed + 1)
        )
        result: dict[str, pd.DataFrame] = {}
        for name, limit in limits.items():
            frame = campaigns[campaigns["split"] == name].sort_values("split_order")
            result[name] = frame.head(limit).reset_index(drop=True) if limit else frame
        return result

    def load_stats(self, campaign_ids: Iterable[int]) -> dict[int, pd.DataFrame]:
        identifiers = sorted({int(value) for value in campaign_ids})
        if not identifiers:
            return {}
        placeholders = ",".join("?" for _ in identifiers)
        stats = _sql_path(self.stats_path)
        with duckdb.connect() as connection:
            frame = connection.execute(
                f"""
                SELECT campaign_id, period, contact_price_bin,
                       AuctionVisibilitySurplus, AuctionClicksSurplus,
                       AuctionContactsSurplus, AuctionWinBidSurplus, AuctionCount
                FROM read_parquet('{stats}')
                WHERE campaign_id IN ({placeholders})
                ORDER BY campaign_id, period, contact_price_bin
                """,
                identifiers,
            ).df()
        return {
            int(campaign_id): group.reset_index(drop=True)
            for campaign_id, group in frame.groupby("campaign_id", sort=False)
        }

    def learn_traffic_weights(self, campaign_ids: Iterable[int]) -> np.ndarray:
        """Estimate hour-of-week traffic using training campaigns and auction counts."""
        identifiers = sorted({int(value) for value in campaign_ids})
        if not identifiers:
            return np.ones(168, dtype=float)
        placeholders = ",".join("?" for _ in identifiers)
        stats = _sql_path(self.stats_path)
        with duckdb.connect() as connection:
            frame = connection.execute(
                f"""
                SELECT CAST((floor(period / 3600) + 72) % 168 AS INTEGER) AS hour_of_week,
                       sum(AuctionCount) AS auctions
                FROM read_parquet('{stats}')
                WHERE campaign_id IN ({placeholders})
                GROUP BY hour_of_week
                ORDER BY hour_of_week
                """,
                identifiers,
            ).df()
        weights = np.zeros(168, dtype=float)
        weights[frame["hour_of_week"].to_numpy(dtype=int)] = frame["auctions"].to_numpy(dtype=float)
        return weights if float(weights.sum()) > 0 else np.ones(168, dtype=float)


def campaign_from_row(row: pd.Series) -> Campaign:
    return Campaign(
        campaign_id=int(row.campaign_id),
        item_id=int(row.item_id),
        loc_id=int(row.loc_id),
        region_id=int(row.region_id),
        logical_category=float(row.logical_category),
        microcat_ext=int(row.microcat_ext),
        start=int(row.campaign_start),
        end=int(row.campaign_end),
        budget=float(row.auction_budget),
    )


def split_manifest(frames: dict[str, pd.DataFrame], seed: int) -> dict[str, object]:
    return {
        "seed": seed,
        "method": "BLAKE2b(campaign_id, seed), 60/20/20 campaign-level split",
        "splits": {
            name: [int(value) for value in frame["campaign_id"].tolist()]
            for name, frame in frames.items()
        },
    }


def campaign_manifest(row: pd.Series) -> dict[str, object]:
    campaign = campaign_from_row(row)
    return asdict(campaign)
