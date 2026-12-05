"""Cluster expansion: from one seed, find the operator's sibling domains.

TODO(discovery): implement the logic (to be specified). Signals:

* favicon mmh3 hash
* tracker / analytics IDs
* TLS certificate SAN entries
* NS pairs
* APK package name
* serial / naming patterns

Output: list of *registrable domains* for ``cluster_claim`` and
``KLASTER_*`` items. Dedup subdomains of the same registered domain.
"""

from __future__ import annotations


def expand_cluster(seed: str, *args: object, **kwargs: object) -> list[str]:
    raise NotImplementedError("discovery.expand.expand_cluster not implemented yet")
