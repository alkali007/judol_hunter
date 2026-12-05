"""Alternative-link / mirror discovery.

Emits: LINK_ALT.

Parse public "link alternatif" pages and collect at least 2 mirrors with the
URL that proves each. Do not follow auth-only areas.
"""

from __future__ import annotations

from ..models import Evidence
from .context import CollectorContext


def collect(ctx: CollectorContext) -> list[Evidence]:
    raise NotImplementedError("links.collect not implemented yet")
