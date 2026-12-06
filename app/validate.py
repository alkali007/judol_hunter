"""Pre-submit validation = the playbook's checklist, encoded.

Returns a list of :class:`Issue` (severity ``error`` blocks submit,
``warning`` is advisory). Mirrors ``CONTEXT.md`` constraints so we never
ship a submission that silently scores 0.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .catalog import (
    CLUSTER_CAP,
    DEEP_PREFIX,
    ITEMS,
    MAX_CLAIMS_BYTES,
    MAX_ITEMS,
    MAX_PDF_BYTES,
    REF_REQUIRED,
    is_known,
    points,
)
from .models import Submission


@dataclass
class Issue:
    severity: str  # "error" | "warning"
    message: str


def _pdf_info(path: Path) -> tuple[int, bool]:
    """Return (page_count, has_text_layer)."""
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = len(reader.pages)
    text = "".join(
        (reader.pages[i].extract_text() or "") for i in range(min(pages, 3))
    )
    return pages, bool(text.strip())


def validate_submission(
    sub: Submission,
    *,
    pdf_path: Path | str | None = None,
    claims_bytes: bytes | None = None,
    now: datetime | None = None,
) -> list[Issue]:
    issues: list[Issue] = []

    # --- AI usage (missing "deepseek" => whole submission scores 0) ---
    if not any("deepseek" in (a or "").lower() for a in sub.ai_used):
        issues.append(
            Issue(
                "error",
                "ai_used must mention 'deepseek' or the whole submission scores 0",
            )
        )

    # --- claims array ---
    n = len(sub.claims)
    if n < 1:
        issues.append(Issue("error", "claims must contain at least 1 item"))
    if n > MAX_ITEMS:
        issues.append(Issue("error", f"claims has {n} items (max {MAX_ITEMS})"))

    seen: set[str] = set()
    has_low = has_five = has_auto = has_juri = False
    for item in sub.claims:
        code = item.item_code
        if code.startswith(DEEP_PREFIX):
            issues.append(
                Issue("error", f"{code}: DEEP_* evidence is not accepted at imphnen.dev")
            )
            continue
        if not is_known(code):
            issues.append(
                Issue("warning", f"{code}: unknown item_code — ignored by the site")
            )
            continue
        if code in seen:
            issues.append(
                Issue("warning", f"{code}: duplicate item_code — each counts once")
            )
        seen.add(code)

        p = points(code)
        klass = ITEMS[code].klass.value
        if 1 <= p <= 4:
            has_low = True
        if p == 5:
            has_five = True
        if klass == "AUTO":
            has_auto = True
        if klass == "JURI":
            has_juri = True

        if code in REF_REQUIRED and not (item.ref_id and item.ref_id.strip()):
            issues.append(Issue("error", f"{code}: ref_id is required (ticket/aduan id)"))
        if item.evidence_page < 1:
            issues.append(Issue("error", f"{code}: evidence_page must be >= 1"))

    if has_five and not has_low:
        issues.append(
            Issue(
                "error",
                "point-5 items require at least one valid 1-4 point item "
                "in the same submission",
            )
        )
    if has_juri and not has_auto:
        issues.append(
            Issue(
                "warning",
                "JURI items are only scored if there is at least one valid AUTO item",
            )
        )
    if len(sub.cluster_claim) > 200:
        issues.append(Issue("error", "cluster_claim has more than 200 domains"))

    # --- claims.json size ---
    if claims_bytes is not None and len(claims_bytes) > MAX_CLAIMS_BYTES:
        issues.append(
            Issue(
                "error",
                f"claims.json is {len(claims_bytes)} bytes (max {MAX_CLAIMS_BYTES})",
            )
        )

    # --- found_at recency (max 24h before submit) ---
    ref_now = now or datetime.now(timezone.utc)
    delta = ref_now - sub.found_at
    if delta > timedelta(hours=24):
        issues.append(
            Issue(
                "warning",
                f"found_at is {delta} old — must be within 24h of submit",
            )
        )
    elif delta < timedelta(0):
        issues.append(Issue("warning", "found_at is in the future"))

    # --- dossier PDF ---
    if pdf_path is not None:
        path = Path(pdf_path)
        if not path.exists():
            issues.append(Issue("error", f"PDF not found: {path}"))
        else:
            size = path.stat().st_size
            if size > MAX_PDF_BYTES:
                issues.append(
                    Issue("error", f"PDF is {size} bytes (max {MAX_PDF_BYTES})")
                )
            try:
                pages, has_text = _pdf_info(path)
                if not has_text:
                    issues.append(
                        Issue(
                            "warning",
                            "PDF has little/no text layer (scanned?) — "
                            "all items may wait for the jury",
                        )
                    )
                for item in sub.claims:
                    if item.evidence_page > pages:
                        issues.append(
                            Issue(
                                "error",
                                f"{item.item_code}: evidence_page "
                                f"{item.evidence_page} > PDF page count {pages}",
                            )
                        )
            except Exception as exc:  # noqa: BLE001
                issues.append(Issue("error", f"cannot read PDF: {exc}"))

            # A cited page must really contain the item's evidence row, or the
            # judge reads the wrong page and the item silently scores 0.
            from .dossier.measure import find_claim_page_problems

            cited = {item.item_code: item.evidence_page for item in sub.claims}
            try:
                for problem in find_claim_page_problems(path, cited):
                    issues.append(Issue("error", f"evidence_page: {problem}"))
            except Exception as exc:  # noqa: BLE001
                issues.append(
                    Issue("warning", f"cannot verify evidence pages: {exc}")
                )

    return issues


def format_issues(issues: list[Issue]) -> str:
    if not issues:
        return "OK: no issues found."
    lines = []
    for issue in issues:
        lines.append(f"[{issue.severity.upper()}] {issue.message}")
    return "\n".join(lines)


def has_errors(issues: list[Issue]) -> bool:
    return any(i.severity == "error" for i in issues)
