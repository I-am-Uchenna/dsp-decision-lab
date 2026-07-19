from __future__ import annotations

import hashlib
import http.client
import json
import time
import urllib.error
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
    "campaigns.csv": {
        "bytes": 967_021,
        "sha256": "d8a3327e4507514594ffc6e36779c10d1c306d98cf11b4b2da5018dadf8ba5a9",
    },
    "stats.csv": {
        "bytes": 1_322_967_758,
        "sha256": "2300d49fd65cd68cc858c7ba61e5a95084ff24d11d3552c309ff4d424e022805",
    },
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
    for name, specification in BAT_FILES.items():
        expected_size = int(specification["bytes"])
        expected_hash = str(specification["sha256"])
        destination = raw_dir / name
        valid_existing = (
            destination.exists()
            and destination.stat().st_size == expected_size
            and sha256_file(destination) == expected_hash
        )
        if force or not valid_existing:
            partial = destination.with_suffix(destination.suffix + ".part")
            if force and partial.exists():
                partial.unlink()
            for attempt in range(4):
                try:
                    resume_at = partial.stat().st_size if partial.exists() else 0
                    if resume_at >= expected_size:
                        partial.unlink()
                        resume_at = 0
                    headers = {"User-Agent": "dsp-decision-lab/0.2"}
                    if resume_at:
                        headers["Range"] = f"bytes={resume_at}-"
                    request = urllib.request.Request(f"{BAT_BASE_URL}/{name}", headers=headers)
                    with urllib.request.urlopen(request, timeout=60) as response:
                        continued = resume_at > 0 and getattr(response, "status", 200) == 206
                        with partial.open("ab" if continued else "wb") as output:
                            while chunk := response.read(8 * 1024 * 1024):
                                output.write(chunk)
                    break
                except (
                    TimeoutError,
                    OSError,
                    http.client.IncompleteRead,
                    http.client.RemoteDisconnected,
                    urllib.error.URLError,
                ):
                    if attempt == 3:
                        raise
                    time.sleep(2**attempt)
            if partial.stat().st_size != expected_size:
                raise ValueError(
                    f"partial {name} has {partial.stat().st_size:,} bytes; "
                    f"expected {expected_size:,}"
                )
            if sha256_file(partial) != expected_hash:
                raise ValueError(f"partial {name} failed SHA-256 verification")
            partial.replace(destination)
        size = destination.stat().st_size
        if size != expected_size:
            raise ValueError(f"{name} has {size:,} bytes; expected {expected_size:,}")
        actual_hash = sha256_file(destination)
        if actual_hash != expected_hash:
            raise ValueError(f"{name} failed SHA-256 verification")
        manifest[name] = {
            "url": f"{BAT_BASE_URL}/{name}",
            "bytes": size,
            "sha256": actual_hash,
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
        invalid_campaigns = connection.execute(
            f"""
            SELECT count(*) FROM read_parquet('{campaigns_parquet}')
            WHERE campaign_id IS NULL OR auction_budget <= 0
               OR campaign_end <= campaign_start
            """
        ).fetchone()[0]
        invalid_stats = connection.execute(
            f"""
            SELECT count(*) FROM read_parquet('{stats_parquet}')
            WHERE campaign_id IS NULL OR period IS NULL OR contact_price_bin IS NULL
               OR AuctionCount < 0 OR AuctionVisibilitySurplus < 0
               OR AuctionClicksSurplus < 0 OR AuctionContactsSurplus < 0
               OR AuctionWinBidSurplus < 0
            """
        ).fetchone()[0]
        orphan_stats = connection.execute(
            f"""
            SELECT count(*) FROM (
                SELECT DISTINCT s.campaign_id
                FROM read_parquet('{stats_parquet}') s
                LEFT JOIN read_parquet('{campaigns_parquet}') c USING (campaign_id)
                WHERE c.campaign_id IS NULL
            )
            """
        ).fetchone()[0]
    if invalid_campaigns or invalid_stats or orphan_stats:
        raise ValueError(
            "BAT integrity failure: "
            f"invalid_campaigns={invalid_campaigns}, invalid_stats={invalid_stats}, "
            f"orphan_stats={orphan_stats}"
        )
    summary = {
        "campaign_rows": int(campaign_count),
        "stats_rows": int(stats_count),
        "invalid_campaign_rows": int(invalid_campaigns),
        "invalid_stats_rows": int(invalid_stats),
        "orphan_campaign_ids": int(orphan_stats),
    }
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
        self,
        seed: int,
        min_hours: int,
        max_hours: int,
        limits: dict[str, int],
        group_column: str = "item_id",
    ) -> dict[str, pd.DataFrame]:
        campaigns = self.eligible_campaigns(min_hours, max_hours).copy()
        allowed_groups = {"campaign_id", "item_id", "loc_id", "region_id", "microcat_ext"}
        if group_column not in allowed_groups:
            raise ValueError(f"split group must be one of {sorted(allowed_groups)}")
        campaigns["split"] = campaigns[group_column].map(lambda value: split_name(int(value), seed))
        campaigns["split_order"] = campaigns[group_column].map(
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

    def learn_traffic_profiles(
        self,
        campaign_ids: Iterable[int],
        minimum_region_campaigns: int = 8,
        shrinkage: float = 20.0,
    ) -> tuple[np.ndarray, dict[int, np.ndarray], dict[int, int]]:
        """Learn campaign-normalized global and shrunk region traffic profiles."""
        identifiers = sorted({int(value) for value in campaign_ids})
        if not identifiers:
            return np.ones(168, dtype=float), {}, {}
        placeholders = ",".join("?" for _ in identifiers)
        stats = _sql_path(self.stats_path)
        campaigns = _sql_path(self.campaigns_path)
        with duckdb.connect() as connection:
            frame = connection.execute(
                f"""
                WITH hourly AS (
                    SELECT campaign_id,
                           CAST((floor(period / 3600) + 72) % 168 AS INTEGER) AS hour_of_week,
                           sum(AuctionCount) AS auctions
                    FROM read_parquet('{stats}')
                    WHERE campaign_id IN ({placeholders})
                    GROUP BY campaign_id, hour_of_week
                ), totals AS (
                    SELECT campaign_id, sum(auctions) AS total_auctions
                    FROM hourly GROUP BY campaign_id
                ), shares AS (
                    SELECT h.campaign_id, h.hour_of_week,
                           h.auctions / nullif(t.total_auctions, 0) AS traffic_share
                    FROM hourly h JOIN totals t USING (campaign_id)
                )
                SELECT s.campaign_id, c.region_id, s.hour_of_week, s.traffic_share
                FROM shares s
                JOIN read_parquet('{campaigns}') c USING (campaign_id)
                ORDER BY s.campaign_id, s.hour_of_week
                """,
                identifiers,
            ).df()
        campaign_count = max(1, frame["campaign_id"].nunique())
        global_weights = np.zeros(168, dtype=float)
        global_group = frame.groupby("hour_of_week")["traffic_share"].sum()
        global_weights[global_group.index.to_numpy(dtype=int)] = (
            global_group.to_numpy(dtype=float) / campaign_count
        )
        if float(global_weights.sum()) <= 0:
            global_weights = np.ones(168, dtype=float)
        global_weights /= global_weights.sum()

        region_profiles: dict[int, np.ndarray] = {}
        region_counts: dict[int, int] = {}
        for region, group in frame.groupby("region_id"):
            count = int(group["campaign_id"].nunique())
            region_counts[int(region)] = count
            if count < minimum_region_campaigns:
                continue
            raw = np.zeros(168, dtype=float)
            hourly = group.groupby("hour_of_week")["traffic_share"].sum()
            raw[hourly.index.to_numpy(dtype=int)] = hourly.to_numpy(dtype=float) / count
            if float(raw.sum()) <= 0:
                continue
            raw /= raw.sum()
            weight = count / (count + max(shrinkage, 0.0))
            region_profiles[int(region)] = weight * raw + (1.0 - weight) * global_weights
        return global_weights, region_profiles, region_counts


def campaign_from_row(row: pd.Series, fixed_target_cpc: float = 100.0) -> Campaign:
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
        fixed_target_cpc=fixed_target_cpc,
    )


def split_manifest(
    frames: dict[str, pd.DataFrame], seed: int, group_column: str
) -> dict[str, object]:
    return {
        "seed": seed,
        "method": f"BLAKE2b({group_column}, seed), 60/20/20 group-disjoint split",
        "group_column": group_column,
        "splits": {
            name: [int(value) for value in frame["campaign_id"].tolist()]
            for name, frame in frames.items()
        },
        "groups": {
            name: sorted({int(value) for value in frame[group_column].tolist()})
            for name, frame in frames.items()
        },
    }


def campaign_manifest(row: pd.Series) -> dict[str, object]:
    campaign = campaign_from_row(row)
    return asdict(campaign)
