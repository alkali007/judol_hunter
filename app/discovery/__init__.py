"""Automated discovery of candidate judol domains (upstream of submissions).

This is intentionally a stub: the discovery logic will be specified and
implemented separately. It feeds the per-seed pipeline a list of candidate
``seed_domain`` values (distinct operators, not subdomains).
"""

from .expand import expand_cluster
from .infra import (
    certificate_siblings,
    same_brand,
    scan_record,
    tls_certificate,
)
from .seeds import discover_seeds

__all__ = [
    "discover_seeds",
    "expand_cluster",
    "certificate_siblings",
    "same_brand",
    "scan_record",
    "tls_certificate",
]
