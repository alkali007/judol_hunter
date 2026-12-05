"""Judol element extraction from public page text.

Emits: EVID_KEYWORD.

Look for: RTP, deposit/WD, bonus, pasaran/togel, min/max deposit, live chat,
promo countdown. Use Netra for classification/extraction when helpful; keep
raw quotes for the dossier.
"""

from __future__ import annotations

from ..models import Evidence
from .context import CollectorContext


def collect(ctx: CollectorContext) -> list[Evidence]:
    raise NotImplementedError("content.collect not implemented yet")
