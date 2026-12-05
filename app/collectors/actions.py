"""Action / takedown tracking (human-in-the-loop).

Emits: ACT_TICKET, ACT_ADUAN, ACT_ACK, ACT_AD, ACT_NXDOMAIN, ACT_BLOCK,
ACT_MULTIRAIL, ACT_FULL.

These require *real* actions (abuse tickets, aduan Komdigi/TrustPositif,
re-checks after takedown). The collector records the ``ref_id`` and the
evidence page; it does not fabricate tickets. Only the highest action
milestone counts (enforced in score.py).
"""

from __future__ import annotations

from ..models import Evidence
from .context import CollectorContext


def collect(ctx: CollectorContext) -> list[Evidence]:
    raise NotImplementedError("actions.collect not implemented yet")
