"""Adapters from external advertising datasets into stable internal contracts."""

from .auctionnet import AuctionNetColumns, normalize_auctionnet
from .canonical import AUCTION_COLUMNS, validate_auction_events
from .mac import MACColumns, normalize_mac_values

__all__ = [
    "AUCTION_COLUMNS",
    "AuctionNetColumns",
    "MACColumns",
    "normalize_auctionnet",
    "normalize_mac_values",
    "validate_auction_events",
]
