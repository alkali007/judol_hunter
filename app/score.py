"""Local scoring simulator.

Replicates the *deterministic* parts of ``CONTEXT.md`` so we can estimate
points before submitting:

* only known, non-``DEEP_*`` item codes count (each once);
* point-5 items need a valid 1-4 item in the same submission;
* JURI items need at least one valid AUTO item;
* per-operator (per-seed) score is capped at :data:`CLUSTER_CAP` (20);
* the 5th+ operator by a team is multiplied by 0.5.

Not modelled here: first-reporter crediting, "best payment package", and the
team-level ordering of operators (these need cross-submission state).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .catalog import CLUSTER_CAP, DEEP_PREFIX, ITEMS, is_known, points
from .models import Submission


@dataclass
class ItemScore:
    item_code: str
    points: int
    klass: str
    counted: bool
    reason: str = ""


@dataclass
class ScoreResult:
    raw: int = 0
    effective: int = 0
    operator_rank: int = 1
    cap: int = CLUSTER_CAP
    items: list[ItemScore] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def score_submission(sub: Submission, *, operator_rank: int = 1) -> ScoreResult:
    seen: set[str] = set()
    items: list[ItemScore] = []

    for claim in sub.claims:
        code = claim.item_code
        if code in seen:
            items.append(ItemScore(code, 0, "-", False, "duplicate"))
            continue
        seen.add(code)
        if code.startswith(DEEP_PREFIX) or not is_known(code):
            items.append(ItemScore(code, 0, "-", False, "unknown/rejected"))
            continue
        items.append(ItemScore(code, points(code), ITEMS[code].klass.value, True))

    valid = [i for i in items if i.counted]
    has_low = any(1 <= i.points <= 4 for i in valid)
    has_auto = any(i.klass == "AUTO" for i in valid)

    for item in valid:
        if item.points == 5 and not has_low:
            item.counted = False
            item.reason = "no valid 1-4 item in submission"
        elif item.klass == "JURI" and not has_auto:
            item.counted = False
            item.reason = "no valid AUTO item in submission"

    raw = sum(i.points for i in valid if i.counted)
    effective = min(raw, CLUSTER_CAP)
    warnings: list[str] = []
    if effective < raw:
        warnings.append(f"cluster cap applied: {raw} -> {effective}")
    if operator_rank >= 5:
        effective = int(effective * 0.5)
        warnings.append("5th+ operator: score multiplied by 0.5")

    return ScoreResult(
        raw=raw,
        effective=effective,
        operator_rank=operator_rank,
        items=items,
        warnings=warnings,
    )


def format_score(result: ScoreResult) -> str:
    lines = [f"raw={result.raw}  effective={result.effective}  (cap {result.cap})"]
    for item in result.items:
        mark = "counted" if item.counted else "skipped"
        reason = f"  ({item.reason})" if item.reason else ""
        lines.append(
            f"  {item.item_code:<18} {item.points:>1} [{item.klass:<4}] {mark}{reason}"
        )
    for warning in result.warnings:
        lines.append(f"  ! {warning}")
    return "\n".join(lines)
