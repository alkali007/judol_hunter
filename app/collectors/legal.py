"""Legal claims / inconsistencies from footer + terms page.

Emits: LEGAL_CLAIM, LEGAL_INCONSISTENT.

Capture license claims (e.g. "PAGCOR"), ToS presence, 18+ badge, entity name
and address; flag inconsistencies (fake license/entity/address).
"""

from __future__ import annotations

from ..models import Evidence
from .context import CollectorContext


def collect(ctx: CollectorContext) -> list[Evidence]:
    raise NotImplementedError("legal.collect not implemented yet")
