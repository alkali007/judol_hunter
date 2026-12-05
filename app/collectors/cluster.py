"""Cluster / operator expansion.

Emits: KLASTER_SIG1, KLASTER_SIG2, KLASTER_3, KLASTER_10, KLASTER_DOSSIER.

Signals: favicon mmh3 hash, tracker IDs, TLS SAN, NS pairs, APK package,
serial patterns. Dedup by *registrable domain* (subdomains of the same
registered domain score 0 — the "domain farm" rule). Requires >=10 verified
domains for KLASTER_10.
"""

from __future__ import annotations

from ..models import Evidence
from .context import CollectorContext


def collect(ctx: CollectorContext) -> list[Evidence]:
    raise NotImplementedError("cluster.collect not implemented yet")
