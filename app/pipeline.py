"""End-to-end orchestration for a single seed domain.

Flow: workspace -> real-Chrome capture (homepage + deposit) -> collectors ->
assemble dossier (cover, claims, evidence, method, closing) + claims.json ->
validate -> score -> copy to an upload-ready ``upload/`` folder.
"""

from __future__ import annotations

import json
import shutil
import sys
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from .collectors import run_all
from .collectors.context import CollectorContext
from .config import Settings
from .crawl.crawler import CrawlResult, Page, crawl
from .crawl.page_classify import classify
from .dossier.builder import build_pdf
from .dossier.measure import check_item_pages, resolve_item_pages
from .dossier.page_map import PageAssignment, assign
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
    team: str | None = None,
    contact: str | None = None,
    submission_id: str | None = None,
    solve_cf: bool = True,
    headless: bool = True,
) -> int:
    settings = settings or Settings.from_env()
    workspace = Workspace(seed, settings.submissions_dir).ensure()
    print(f"[1/7] workspace: {workspace.base}")

    captured = None
    result = None
    deposit_shot = None

    if use_browser:
        print("[2/7] capturing with real Chrome (homepage + deposit) ...")
        from .crawl.browser import capture_site

        site = capture_site(
            f"https://{seed}",
            out_dir=workspace.raw,
            solve_cf=solve_cf,
            headless=headless,
        )
        captured = site.result
        deposit_shot = site.deposit_screenshot
        (workspace.base / "browser.json").write_text(
            json.dumps(captured.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(
            f"      final: {captured.final_url} "
            f"(status {captured.status}, cloudflare={captured.cloudflare}, "
            f"solved={captured.challenge_solved}, "
            f"browser={captured.browser_channel})"
        )
        if captured.challenge_solved:
            print("      Cloudflare challenge cleared (Tab x2 + Space).")
        if captured.cloudflare:
            print(
                "      ! still behind a Cloudflare challenge after Tab x2 + Space — "
                "evidence may only reflect the interstitial. Re-run with --headed "
                "(Turnstile rejects headless Chrome most of the time) from an "
                "Indonesian IP before submitting.",
                file=sys.stderr,
            )
        for hop in captured.redirects:
            print(f"        -> {hop}")
        for page in site.pages:
            print(f"      [{page['kind']:<12}] {page['url']}")
            workspace.save_raw(
                _safe_name(page["url"]) + f"_{page['kind']}.html", page["html"]
            )

        result = CrawlResult()
        for page in site.pages:
            result.pages[page["url"]] = Page(
                page["url"], captured.status, page["html"], {}
            )

        combined = "\n".join(
            dict.fromkeys(page["html"] for page in site.pages if page["html"])
        )
        from .crawl.harvest import format_summary, harvest_domains

        harvested = harvest_domains(
            combined,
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

    elif do_crawl:
        print(f"[2/7] crawling https://{seed} (depth={depth}, max={max_pages}) ...")
        result = crawl(f"https://{seed}", max_depth=depth, max_pages=max_pages)
        if not result.pages:
            print("      no pages fetched over https, trying http ...")
            result = crawl(f"http://{seed}", max_depth=depth, max_pages=max_pages)
        for url, page in result.pages.items():
            bucket = classify(url, page.html)
            print(f"      [{bucket:<8}] {page.status} {url}")
            workspace.save_raw(_safe_name(url) + ".html", page.html)
    else:
        print("[2/7] crawl skipped (--no-crawl)")

    print("[3/7] running collectors ...")
    from .netra import NetraClient

    netra = NetraClient(settings) if settings.netra_api_key else None
    ctx = CollectorContext(
        seed=seed,
        pages=result,
        settings=settings,
        workspace=workspace,
        netra=netra,
        browser=captured,
    )
    try:
        evidence = run_all(ctx) if result is not None else []
    finally:
        if netra is not None:
            netra.close()

    if not evidence:
        print("      no evidence collected (site blocked, empty, or collectors found nothing).")
        print("      raw pages (if any) saved under:", workspace.raw)
        return 0 if allow_empty else 2
    workspace.save_evidence(evidence)
    print(f"      collected {len(evidence)} evidence item(s): " + ", ".join(e.item_code for e in evidence))

    print("[4/7] assembling dossier + claims.json ...")
    now = datetime.now(WIB)
    sub_id = submission_id or ("SUB-" + uuid.uuid4().hex[:8].upper())

    screenshots: dict[str, list[dict]] = {}
    if captured and getattr(captured, "screenshot_path", None):
        screenshots.setdefault("active", []).append(
            {
                "path": captured.screenshot_path,
                "title": "Screenshot halaman utama",
                "caption": f"{captured.final_url} — {captured.title or '-'} "
                f"(diambil {now.isoformat()})",
            }
        )
    if deposit_shot:
        screenshots.setdefault("payment", []).append(
            {
                "path": deposit_shot,
                "title": "Screenshot halaman/modal deposit",
                "caption": f"Halaman deposit (diambil {now.isoformat()})",
            }
        )

    # Provisional page estimate; the real numbers are measured from the rendered
    # PDF below (ReportLab reflows content, so a guess can be off).
    item_page = assign(evidence, screenshots=screenshots).item_page
    tools = ["Playwright (Chrome headless)", "httpx", "crt.sh", "urlscan.io"]
    cluster_claim = getattr(ctx, "cluster_claim", []) or []

    ai_calls = 0
    if workspace.ai_usage_path.exists():
        ai_calls = sum(1 for _ in workspace.ai_usage_path.open(encoding="utf-8"))

    def _submission_for(pages_map: dict[str, int]) -> Submission:
        return Submission(
            submission_id=sub_id,
            team=team,
            seed_domain=seed,
            category_claim=category,
            found_at=now,
            claims=[
                ClaimItem(
                    item_code=ev.item_code,
                    evidence_page=pages_map.get(ev.item_code, 2),
                    ref_id=ev.data.get("ref_id"),
                )
                for ev in evidence
            ],
            cluster_claim=cluster_claim,
            tools_used=tools,
            ai_used=[AI_USED],
            contact=contact,
        )

    def _render(sub: Submission) -> PageAssignment:
        claim_pages = ", ".join(
            f"{c.item_code}=hal {c.evidence_page}" for c in sub.claims
        )
        cover_lines = [
            f"Submission ID: {sub_id}",
            f"Tim: {team or '-'}",
            f"Seed domain: {seed}",
            f"Kategori: {category}",
            f"Waktu temuan: {now.isoformat()}",
            f"Waktu submit: {now.isoformat()}",
            f"Ringkasan: {len(sub.claims)} klaim bukti untuk domain {seed}.",
            "Klaim (item_code -> halaman): " + claim_pages,
            "Pernyataan integritas: seluruh bukti diambil dari halaman publik, "
            "tanpa login, tanpa mengakses .git/.env/log.",
        ]
        method_lines = [
            "Alat: Playwright (Chrome headless), httpx, pengumpulan otomatis.",
            f"AI: {AI_USED}.",
            f"Pemakaian AI: klasifikasi kategori dan ekstraksi field pembayaran; "
            f"{ai_calls} panggilan tercatat di ai_usage.jsonl.",
            "Semua bukti dari halaman publik; data pribadi/kredensial diredaksi.",
            "Tools: " + ", ".join(tools),
        ]
        closing_lines = [
            "Laporan ini disusun untuk pihak berwenang / penyedia layanan.",
            f"Kontak: {contact or '-'}",
            f"Tanggal: {now.date().isoformat()}",
            "Bukti dapat direproduksi dari arsip di raw/ (HAR, screenshot, HTML).",
        ]
        page_assignment = assign(
            evidence,
            cover_lines=cover_lines,
            claims_json_text=sub.model_dump_json(indent=2, exclude_none=True),
            method_lines=method_lines,
            closing_lines=closing_lines,
            screenshots=screenshots,
        )
        build_pdf(workspace.dossier_path, page_assignment.pages)
        return page_assignment

    # Render, measure the real pages from the produced PDF, and re-render until
    # every cited page is the physical page ReportLab actually used.
    submission = _submission_for(dict(item_page))
    for _ in range(3):
        assignment = _render(submission)
        measured = resolve_item_pages(workspace.dossier_path, assignment)
        cited = {c.item_code: c.evidence_page for c in submission.claims}
        unresolved = [ev.item_code for ev in evidence if ev.item_code not in measured]
        if unresolved:
            print(
                "      warning: no dossier section located for: "
                + ", ".join(unresolved)
            )
        if not unresolved and all(cited[code] == page for code, page in measured.items()):
            break
        item_page = {**item_page, **measured}
        submission = _submission_for(item_page)

    cited = {c.item_code: c.evidence_page for c in submission.claims}
    page_problems = check_item_pages(workspace.dossier_path, assignment, cited)
    for problem in page_problems:
        print(f"      WARNING evidence_page: {problem}")
    if not page_problems:
        print(
            "      evidence_page verified against the PDF: "
            + ", ".join(f"{code}=hal {page}" for code, page in cited.items())
        )

    workspace.save_claims(submission)
    print(f"      wrote {workspace.claims_path}")
    print(f"      wrote {workspace.dossier_path}")

    print("[5/7] preparing upload folder ...")
    upload = workspace.base / "upload"
    upload.mkdir(parents=True, exist_ok=True)
    shutil.copy2(workspace.claims_path, upload / "claims.json")
    shutil.copy2(workspace.dossier_path, upload / "dossier.pdf")
    print(f"      upload files: {upload}")

    try:
        from .takedown import build_all

        index = build_all(workspace, seed, contact=contact)
        print(f"      takedown kit: {index}")
    except Exception as exc:  # noqa: BLE001
        print(f"      (takedown kit skipped: {exc})")

    print("[6/7] validating ...")
    issues = validate_submission(
        submission,
        pdf_path=workspace.dossier_path,
        claims_bytes=workspace.claims_path.read_bytes(),
    )
    print(format_issues(issues))

    print("[7/7] projected score ...")
    print(format_score(score_submission(submission)))

    print("\nSiap upload (2 file):")
    print(f"  - {upload / 'claims.json'}")
    print(f"  - {upload / 'dossier.pdf'}")
    return 1 if has_errors(issues) else 0
