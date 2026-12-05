"""Collector registry.

Each collector module exposes ``collect(ctx) -> list[Evidence]``. They read
the already-crawled public pages and emit structured :class:`Evidence` items
tagged with the ``item_code`` they support and a ``page_key`` (dossier
section). Unimplemented collectors raise ``NotImplementedError`` and are
skipped, so the pipeline can run incrementally.

All collectors MUST use public pages only — never ``.git``/``.env``/logs.
"""

from __future__ import annotations

from ..models import Evidence
from . import actions, ads, cluster, content, legal, links, payment, probe
from .context import CollectorContext

COLLECTORS = [probe, content, links, cluster, payment, ads, legal, actions]


def run_all(ctx: CollectorContext) -> list[Evidence]:
    out: list[Evidence] = []
    for module in COLLECTORS:
        try:
            out.extend(module.collect(ctx))
        except NotImplementedError:
            continue
    return out


__all__ = ["CollectorContext", "COLLECTORS", "run_all"]
