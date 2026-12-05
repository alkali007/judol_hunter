"""Advertising + tracker audit (from page source + observed requests).

Emits: ADS_NETWORK, ADS_REDIRECT, ADS_AUDIT, ADS_STORE.

Look for GA/GTM, Meta Pixel, AdSense, affiliate IDs, sponsored placements,
redirect chains to mirrors, APK/Play Store listing.
"""

from __future__ import annotations

from ..models import Evidence
from .context import CollectorContext


def collect(ctx: CollectorContext) -> list[Evidence]:
    raise NotImplementedError("ads.collect not implemented yet")
