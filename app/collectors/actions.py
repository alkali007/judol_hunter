"""Action / takedown tracking (human-in-the-loop).

Emits ACT_* only from a real ``actions.json`` in the workspace, e.g.::

    [
      {"item_code": "ACT_TICKET", "ref_id": "HS-2291-XYZ",
       "note": "abuse hosting IDCloudHost, 5 Des 16:02 WIB"}
    ]

We never fabricate tickets; without this file the collector emits nothing.
"""

from __future__ import annotations

import json

from ..models import Evidence
from .context import CollectorContext


def collect(ctx: CollectorContext) -> list[Evidence]:
    workspace = ctx.workspace
    if workspace is None:
        return []
    path = workspace.base / "actions.json"
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []

    rows = data if isinstance(data, list) else data.get("actions", [])
    evidence: list[Evidence] = []
    for row in rows:
        code = row.get("item_code")
        ref = row.get("ref_id")
        if code and ref:
            evidence.append(
                Evidence(
                    item_code=code,
                    page_key="actions",
                    summary=f"{code}: {ref}",
                    data={"ref_id": ref, "catatan": row.get("note", "")},
                )
            )
    return evidence
