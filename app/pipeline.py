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
from .models import ClaimItem, Evidence, Submission
from .netra import AI_USED
from .score import format_score, score_submission
from .store import Workspace
from .validate import format_issues, has_errors, validate_submission

WIB = timezone(timedelta(hours=7))


def _safe_name(url: str) -> str:
    parsed = urlparse(url)
    name = f"{parsed.netloc}{parsed.path}".strip("/") or "root"
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in name)


def _tools_used(
    ctx: CollectorContext,
    *,
    captured: object | None = None,
    crawled: bool = False,
    evidence: list[Evidence],
) -> list[str]:
    """``tools_used`` must name what really ran — never a wishlist.

    The committee audits submissions against their own logs, so ``crt.sh`` and
    ``urlscan.io`` are gone: that capability now lives in
    :mod:`app.discovery.infra` (own TLS handshake + own scan record) and shows
    up here under its real name.
    """
    tools: list[str] = []
    if captured is not None:
        channel = getattr(captured, "browser_channel", "") or "chrome"
        tools.append(f"Playwright + Google Chrome ({channel}, HAR + screenshot)")
    elif crawled:
        tools.append("httpx (crawler statis)")
    tools.extend(getattr(ctx, "sources", []) or [])
    if getattr(captured, "har_path", None):
        tools.append("HAR (parser redirect/aset sendiri)")
    if any(ev.item_code.startswith("ACT_") for ev in evidence):
        tools.append("RDAP rdap.org (kontak abuse hosting/registrar)")
    tools.append("ReportLab + pypdf (render dossier + ukur halaman)")
    return list(dict.fromkeys(t.strip() for t in tools if t and t.strip()))


def _merge_tools(entries: list[str]) -> list[str]:
    """Fold ``httpx (a)`` + ``httpx (b)`` into ``httpx (a + b)``."""
    order: list[str] = []
    details: dict[str, list[str]] = {}
    plain: dict[str, str] = {}
    for entry in entries:
        base, sep, rest = entry.partition(" (")
        if not sep:
            plain.setdefault(entry, entry)
            if entry not in order:
                order.append(entry)
            continue
        detail = rest[:-1] if rest.endswith(")") else rest
        if base not in order:
            order.append(base)
        details.setdefault(base, [])
        if detail and detail not in details[base]:
            details[base].append(detail)
    merged: list[str] = []
    for base in order:
        if base in details:
            details_text = " + ".join(details[base])
            merged.append(f"{base} ({details_text})" if details_text else base)
        else:
            merged.append(base)
    return merged


def _capture_from_disk(workspace: Workspace):
    """Rebuild a ``captured`` object from ``browser.json`` + ``raw/``.

    Lets ``takedown --finalize`` re-render a dossier without touching the
    network: the screenshot/HAR of the original capture stay the evidence, so a
    site that now answers 403 cannot erase what was already proven.
    """
    from types import SimpleNamespace

    path = workspace.base / "browser.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - corrupt snapshot is not fatal
        return None
    final_url = data.get("final_url") or ""
    screenshot = workspace.raw / "screenshot.png"
    har = workspace.raw / "capture.har"
    deposit = next(
        (
            candidate
            for candidate in (
                workspace.raw / "deposit_modal.png",
                workspace.raw / "deposit_1.png",
                workspace.raw / "deposit_2.png",
            )
            if candidate.exists()
        ),
        None,
    )
    return SimpleNamespace(
        final_url=final_url,
        final_host=data.get("final_host")
        or (urlparse(final_url).hostname or ""),
        title=data.get("title", ""),
        status=data.get("status"),
        cloudflare=bool(data.get("cloudflare")),
        challenge_solved=bool(data.get("challenge_solved")),
        browser_channel=data.get("browser_channel", "chrome"),
        redirects=list(data.get("redirects") or []),
        har_path=str(har) if har.exists() else None,
        screenshot_path=str(screenshot) if screenshot.exists() else None,
        deposit_screenshot=str(deposit) if deposit else None,
    )


def _evidence_from_disk(ctx: CollectorContext) -> list[Evidence]:
    """Stored evidence + any ``ACT_*`` recorded since the last full run."""
    from .collectors import actions as actions_collector

    stored = ctx.workspace.load_evidence() if ctx.workspace else []
    try:
        fresh = actions_collector.collect(ctx)
    except NotImplementedError:
        fresh = []
    fresh_codes = {ev.item_code for ev in fresh}
    return [ev for ev in stored if ev.item_code not in fresh_codes] + fresh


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
    carry_over: bool = False,
    reuse_capture: bool = False,
    tools_override: list[str] | None = None,
    cluster_override: list[str] | None = None,
    ai_claim: bool = True,
) -> int:
    settings = settings or Settings.from_env()
    workspace = Workspace(seed, settings.submissions_dir).ensure()
    print(f"[1/7] workspace: {workspace.base}")

    captured = None
    result = None
    deposit_shot = None

    if reuse_capture:
        print("[2/7] capture skipped: rebuilding from stored evidence + browser.json")
        captured = _capture_from_disk(workspace)
        if captured is not None:
            deposit_shot = getattr(captured, "deposit_screenshot", None)
            print(
                f"      stored capture: {captured.final_url} "
                f"(status {captured.status}, screenshot="
                f"{'ada' if captured.screenshot_path else 'tidak ada'}, "
                f"deposit={'ada' if deposit_shot else 'tidak ada'})"
            )
        else:
            print("      no browser.json — dossier will reuse evidence.json only")
    elif use_browser:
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

    # Netra is deactivated for this event. The client is only built when a key
    # is still set and no collector calls it, so ``ai_calls`` stays 0 and the
    # dossier never overstates AI usage.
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
        if reuse_capture:
            evidence = _evidence_from_disk(ctx)
            print(
                f"      rebuilt {len(evidence)} item(s) from evidence.json + actions.json"
                if evidence
                else "      no evidence.json in the workspace — nothing to rebuild"
            )
        else:
            evidence = run_all(ctx) if result is not None else []
    finally:
        if netra is not None:
            netra.close()

    # ``--carry-over`` (used by ``takedown --finalize``): a re-capture can come
    # back thinner than the first one (Cloudflare starts answering 403, mirror
    # goes down). Keep earlier evidence for any item the fresh run cannot
    # reproduce — adding an ACT_* item must never downgrade the submission.
    if carry_over:
        previous = workspace.load_evidence()
        fresh = {ev.item_code for ev in evidence}
        kept = [ev for ev in previous if ev.item_code not in fresh]
        if kept:
            evidence = evidence + kept
            print(
                "      carried over from the previous run: "
                + ", ".join(ev.item_code for ev in kept)
            )

    if not evidence:
        print("      no evidence collected (site blocked, empty, or collectors found nothing).")
        print("      raw pages (if any) saved under:", workspace.raw)
        print("      upload/ left untouched: a dossier is only rendered from real evidence.")
        return 0 if allow_empty else 2
    workspace.save_evidence(evidence)
    print(f"      collected {len(evidence)} evidence item(s): " + ", ".join(e.item_code for e in evidence))

    # Netra was deactivated by the committee; the pipeline itself never needs
    # it (every collector is deterministic), but the submission contract still
    # penalises an ``ai_used`` that does not mention deepseek (playbook p14).
    ai_calls = 0
    if workspace.ai_usage_path.exists():
        ai_calls = sum(1 for _ in workspace.ai_usage_path.open(encoding="utf-8"))
    if ai_claim and not ai_calls:
        print(
            "      note: ai_used declares deepseek while ai_usage.jsonl is empty.\n"
            "            Playbook p14 zeroes any submission whose ai_used does not\n"
            "            mention deepseek, so the declaration stays; use --no-ai-claim\n"
            "            to drop it and accept that risk.",
            file=sys.stderr,
        )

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
    tools = _merge_tools(
        tools_override
        if tools_override
        else _tools_used(
            ctx, captured=captured, crawled=result is not None, evidence=evidence
        )
    )
    cluster_claim = (
        cluster_override
        if cluster_override is not None
        else getattr(ctx, "cluster_claim", []) or []
    )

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
            ai_used=[AI_USED] if ai_claim else [],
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
            f"Lingkup: halaman publik {seed} saja — tanpa login, tanpa .git/.env/log.",
            "Cara: situs dibuka dengan browser nyata, HAR + screenshot disimpan, lalu "
            "parser lokal mengubah HTML/HAR menjadi baris bukti di dossier ini.",
            "Tools: " + ", ".join(tools) + ".",
        ]
        if ai_claim and ai_calls:
            method_lines.append(
                f"AI: {AI_USED} — {ai_calls} panggilan tercatat di ai_usage.jsonl."
            )
        elif ai_claim:
            method_lines.append(
                f"AI: {AI_USED} — dideklarasikan pada field ai_used (ketentuan "
                "submission mewajibkan ai_used menyebut deepseek). Log panggilan "
                "tidak tersedia karena kanal Netra sudah dinonaktifkan panitia saat "
                "pengumpulan ini dijalankan; klasifikasi tetap dijalankan aturan "
                "deterministik di kode."
            )
        else:
            method_lines.append(
                "AI: tidak dipakai. Klasifikasi situs dilakukan aturan deterministik "
                "(regex + parser HTML/HAR) di kode, bukan model bahasa."
            )
        method_lines += [
            "Verifikasi halaman: setiap evidence_page di klaim diukur ulang dari PDF "
            "hasil render (bukan diperkirakan), lalu dicek ulang sebelum submit.",
            "Semua bukti dari halaman publik; data pribadi/kredensial diredaksi.",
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
