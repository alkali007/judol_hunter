"""Payment instrument extraction from the public deposit page.

Emits: PAY_BANK, PAY_EWALLET, PAY_QRIS, PAY_VA, PAY_MAP, PAY_DOSSIER.

Capture bank name + account number + holder, e-wallet + name, QRIS NMID,
VA prefix + gateway, min/max deposit, operating hours. Render as selectable
text in the dossier (screenshots only as supplement).
"""

from __future__ import annotations

from ..models import Evidence
from .context import CollectorContext


def collect(ctx: CollectorContext) -> list[Evidence]:
    raise NotImplementedError("payment.collect not implemented yet")
