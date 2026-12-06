"""End-to-end orchestration for a single seed domain.

Stages: workspace -> crawl public pages -> collectors -> assemble dossier ->
write claims.json -> validate -> score. Collectors and discovery are stubs
right now, so ``run`` will stop after crawling until they are implemented.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from .collectors import run_all
from .collectors.context import CollectorContext
from .config import Settings
from .crawl.crawler import crawl
from .crawl.page_classify import classify
from .dossier.builder import build_pdf
from .dossier.page_map import assign
from .models import ClaimItem, Submission
from .netra import AI_USED
from .score import format_score, score_submission
from .store import Workspace
from .validate import format_issues, has_errors, validate_submission

WIB = timezone(timedelta(hours=7))


def _safe_name(url: str) -> str:
    parsed = urlparse(url)
    name = f"{parsed.netloc}{parsed.path}".strip("/") or "root"
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in name)


def run(
    seed: str,
    category: str = "judol",
    *,
    settings: Settings | None = None,
    depth: int = 2,
    max_pages: int = 50,
    do_crawl: bool = True,
    use_browser: bool = False,
    allow_empty: bool = False,
) -> int:
    settings = settings or Settings.from_env()
    workspace = Workspace(seed, settings.submissions_dir).ensure()
    print(f"[1/6] workspace: {workspace.base}")

    result = None
    if use_browser:
        print("[2/6] capturing with real Chrome (Playwright) ...")
        from .crawl.browser import capture
        from .crawl.crawler import CrawlResult, Page

        captured = capture(f"https://{seed}", out_dir=workspace.raw)
        (workspace.base / "browser.json").write_text(
            json.dumps(captured.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(
            f"      final: {captured.final_url} "
            f"(status {captured.status}, cloudflare={captured.cloudflare})"
        )
        for hop in captured.redirects:
            print(f"        -> {hop}")
        target = captured.final_host.removeprefix("www.")
        if target and target != seed.removeprefix("www."):
            print(f"      ⚠ cloaked to host: {captured.final_host}")
        workspace.save_raw(_safe_name(captured.requested_url) + ".html", captured.html)

        from .crawl.harvest import format_summary, harvest_domains

        harvested = harvest_domains(
            captured.html,
            base_url=captured.final_url,
            title=captured.title,
            primary_host=captured.final_host,
            har_path=captured.har_path,
        )
        (workspace.base / "domains.json").write_text(
            json.dumps(harvested.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        if harvested.candidates:
            print("      candidate operator domains:")
            print(format_summary(harvested))

        result = CrawlResult()
        result.pages[captured.requested_url] = Page(
            captured.requested_url, captured.status, captured.html, {}
        )
        if captured.final_url != captured.requested_url:
            result.pages[captured.final_url] = Page(
                captured.final_url, captured.status, captured.html, {}
            )
    elif do_crawl:
        print(f"[2/6] crawling https://{seed} (depth={depth}, max={max_pages}) ...")
        result = crawl(f"https://{seed}", max_depth=depth, max_pages=max_pages)
        if not result.pages:
            print("      no pages fetched over https, trying http ...")
            result = crawl(f"http://{seed}", max_depth=depth, max_pages=max_pages)
        for url, page in result.pages.items():
            bucket = classify(url, page.html)
            print(f"      [{bucket:<8}] {page.status} {url}")
            workspace.save_raw(_safe_name(url) + ".html", page.html)
    else:
        print("[2/6] crawl skipped (--no-crawl)")

    print("[3/6] running collectors ...")
    from .netra import NetraClient

    netra = NetraClient(settings) if settings.netra_api_key else None
    ctx = CollectorContext(
        seed=seed,
        pages=result,
        settings=settings,
        workspace=workspace,
        netra=netra,
    )
    try:
        evidence = run_all(ctx) if result is not None else []
    finally:
        if netra is not None:
            netra.close()

    if not evidence:
        print("      no evidence yet — collectors + discovery are stubs.")
        print("      raw pages (if any) saved under:", workspace.raw)
        return 0 if allow_empty else 2
    workspace.save_evidence(evidence)
    print(f"      collected {len(evidence)} evidence item(s)")

    print("[4/6] assembling dossier + claims.json ...")
    assignment = assign(evidence)
    claims = [
        ClaimItem(
            item_code=ev.item_code,
            evidence_page=assignment.item_page.get(ev.item_code, 3),
            ref_id=ev.data.get("ref_id"),
        )
        for ev in evidence
    ]
    submission = Submission(
        seed_domain=seed,
        category_claim=category,
        found_at=datetime.now(WIB),
        claims=claims,
        ai_used=[AI_USED],
    )
    assignment = assign(
        evidence,
        claims_json_text=submission.model_dump_json(indent=2, exclude_none=True),
    )
    build_pdf(workspace.dossier_path, assignment.pages)
    workspace.save_claims(submission)
    print(f"      wrote {workspace.claims_path}")
    print(f"      wrote {workspace.dossier_path}")

    print("[5/6] validating ...")
    issues = validate_submission(
        submission,
        pdf_path=workspace.dossier_path,
        claims_bytes=workspace.claims_path.read_bytes(),
    )
    print(format_issues(issues))

    print("[6/6] projected score ...")
    print(format_score(score_submission(submission)))
    return 1 if has_errors(issues) else 0
