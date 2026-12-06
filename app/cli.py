"""Command-line interface: ``python -m app <command>``."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .config import REPO_ROOT, Settings
from .models import Submission
from .score import format_score, score_submission
from .store import Workspace
from .validate import format_issues, has_errors, validate_submission

OFFLINE_HINT = (
    "  Perintah offline yang aman di lokal: init, validate, score, repair,\n"
    "  harvest, selfcheck, takedown --record, actions --add / --status.\n"
    "  Override (tidak disarankan): set JUDOL_ALLOW_LOCAL_NET=1"
)


def _load(path: str | Path) -> Submission:
    return Submission.model_validate_json(Path(path).read_text(encoding="utf-8"))


def _on_ci() -> bool:
    """True when running inside GitHub Actions (or another CI runner)."""
    return bool(os.environ.get("GITHUB_ACTIONS") or os.environ.get("CI"))


def _may_touch_target(command: str) -> bool:
    """Allow network-touching commands only on a CI runner.

    Situs judol membawa JS berbahaya/malware: satu kunjungan dari perangkat
    pribadi sudah cukup jadi masalah. Semua yang menghubungi domain target
    (run, browse, actions [packet/verify], takedown [kit/finalize]) harus
    jalan lewat workflow_dispatch, lalu hasilnya diambil dari artifact.
    Lihat AGENTS.md bagian "Keselamatan (jangan dilanggar)".
    """
    if _on_ci():
        return True
    if os.environ.get("JUDOL_ALLOW_LOCAL_NET") == "1":
        print(
            f"WARNING: '{command}' menghubungi domain target dari mesin lokal "
            "(JUDOL_ALLOW_LOCAL_NET=1). Disarankan lewat workflow_dispatch.",
            file=sys.stderr,
        )
        return True
    print(
        f"REFUSED: '{command}' menghubungi domain target — jalankan lewat GitHub Actions.\n"
        "  Actions > collect > Run workflow (workflow_dispatch), lalu ambil artifact.\n"
        + OFFLINE_HINT,
        file=sys.stderr,
    )
    return False


def cmd_run(args: argparse.Namespace) -> int:
    if not _may_touch_target("run"):
        return 3
    from .pipeline import run

    return run(
        args.seed,
        args.category,
        depth=args.depth,
        max_pages=args.max_pages,
        do_crawl=not args.no_crawl,
        use_browser=args.browser,
        allow_empty=args.allow_empty,
        team=args.team,
        contact=args.contact,
        submission_id=args.submission_id,
        solve_cf=not args.no_solve_cf,
        headless=not args.headed,
        carry_over=args.carry_over,
        ai_claim=not args.no_ai_claim,
    )


def cmd_init(args: argparse.Namespace) -> int:
    workspace = Workspace(args.seed, Settings.from_env().submissions_dir).ensure()
    print("workspace:", workspace.base)
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    settings = Settings.from_env()
    if args.claims:
        sub = _load(args.claims)
        claims_path = Path(args.claims)
        pdf_path = args.pdf
    else:
        if not args.seed:
            print("provide --claims <file> or --seed <domain>")
            return 2
        workspace = Workspace(args.seed, settings.submissions_dir)
        sub = workspace.load_claims()
        claims_path = workspace.claims_path
        pdf_path = args.pdf or workspace.dossier_path

    issues = validate_submission(
        sub, pdf_path=pdf_path, claims_bytes=claims_path.read_bytes()
    )
    print(format_issues(issues))
    return 1 if has_errors(issues) else 0


def cmd_repair(args: argparse.Namespace) -> int:
    """Re-point claims at the physical page that really holds each evidence row."""
    import shutil

    from .dossier.measure import corrected_item_pages, find_claim_page_problems

    settings = Settings.from_env()
    if args.claims:
        claims_path = Path(args.claims)
        pdf_path = Path(args.pdf) if args.pdf else None
    elif args.seed:
        workspace = Workspace(args.seed, settings.submissions_dir)
        claims_path = workspace.claims_path
        pdf_path = Path(args.pdf) if args.pdf else workspace.dossier_path
    else:
        print("provide --seed <domain> or --claims <file> [--pdf <file>]")
        return 2

    if pdf_path is None or not pdf_path.exists():
        print(f"PDF not found: {pdf_path}")
        return 2
    if not claims_path.exists():
        print(f"claims.json not found: {claims_path}")
        return 2

    sub = _load(claims_path)
    before = {item.item_code: item.evidence_page for item in sub.claims}
    after = corrected_item_pages(pdf_path, before)

    changed = {code: (before[code], after[code]) for code in before if before[code] != after[code]}
    if not changed:
        print("nothing to repair: every evidence_page already points at its row.")
    else:
        backup = claims_path.with_suffix(claims_path.suffix + ".bak")
        shutil.copy2(claims_path, backup)
        print(f"backup: {backup}")
        for code, (old, new) in changed.items():
            print(f"  {code}: hal {old} -> hal {new}")
        for item in sub.claims:
            item.evidence_page = after.get(item.item_code, item.evidence_page)
        sub = Submission.model_validate(sub.model_dump())
        claims_path.write_text(
            sub.model_dump_json(indent=2, exclude_none=True), encoding="utf-8"
        )
        upload = claims_path.parent / "upload" / "claims.json"
        if upload.exists():
            upload.write_text(
                sub.model_dump_json(indent=2, exclude_none=True), encoding="utf-8"
            )
            print(f"updated upload copy: {upload}")

    print("\n== re-check ==")
    problems = find_claim_page_problems(
        pdf_path, {item.item_code: item.evidence_page for item in sub.claims}
    )
    issues = validate_submission(
        sub, pdf_path=pdf_path, claims_bytes=claims_path.read_bytes()
    )
    print(format_issues(issues))
    return 1 if (problems or has_errors(issues)) else 0


def cmd_score(args: argparse.Namespace) -> int:
    sub = _load(args.claims)
    result = score_submission(sub, operator_rank=args.operator_rank)
    print(format_score(result))
    return 0


def cmd_actions(args: argparse.Namespace) -> int:
    from .report import add_action, build_packet, format_status, status_summary, verify

    settings = Settings.from_env()
    workspace = Workspace(args.seed, settings.submissions_dir).ensure()

    if args.status:
        print(format_status(status_summary(workspace, seed=args.seed)))
        return 0
    if args.add:
        if not args.ref:
            print("--add requires --ref <ticket/number>")
            return 2
        path = add_action(workspace, args.add, args.ref, args.note or "")
        print(f"recorded {args.add} ref={args.ref} -> {path}")
        return 0
    if args.verify:
        if not _may_touch_target("actions --verify"):
            return 3
        return verify(workspace, args.seed)

    if not _may_touch_target("actions"):
        return 3
    packet = build_packet(workspace, args.seed, contact=args.contact)
    print(f"packet written: {packet}")
    print(f"recipients   : {workspace.base / 'actions_recipients.json'}")
    return 0


def cmd_takedown(args: argparse.Namespace) -> int:
    from .report import add_action
    from .takedown import build_all, finalize

    settings = Settings.from_env()
    workspace = Workspace(args.seed, settings.submissions_dir).ensure()

    if args.finalize:
        if not _may_touch_target("takedown --finalize"):
            return 3
        return finalize(
            args.seed,
            contact=args.contact,
            team=args.team,
            submission_id=args.submission_id,
            recapture=args.recapture,
        )
    if args.record:
        if not args.ref:
            print("--record requires --ref <ticket/number>")
            return 2
        path = add_action(workspace, args.record, args.ref, args.note or "")
        print(f"recorded {args.record} ref={args.ref} -> {path}")
        return 0

    if not _may_touch_target("takedown"):
        return 3
    index = build_all(workspace, args.seed, contact=args.contact)
    print(f"takedown kit: {index}")
    print(f"folder      : {index.parent}")
    return 0


def cmd_browse(args: argparse.Namespace) -> int:
    if not _may_touch_target("browse"):
        return 3
    from .crawl.browser import capture
    from .crawl.harvest import format_summary, harvest_domains

    settings = Settings.from_env()
    if args.out:
        out_dir = Path(args.out)
    else:
        slug = "".join(
            c if (c.isalnum() or c in "._-") else "_" for c in args.url
        )
        out_dir = settings.submissions_dir / "_browse" / slug
    out_dir = Path(out_dir)

    result = capture(
        args.url,
        out_dir=out_dir,
        mobile=args.mobile,
        channel=args.channel,
        solve_cf=not args.no_solve_cf,
        headless=not args.headed,
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = result.to_dict()
    (out_dir / "browser.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out_dir / "page.html").write_text(
        result.html or "", encoding="utf-8", errors="replace"
    )

    harvested = harvest_domains(
        result.html,
        base_url=result.final_url,
        title=result.title,
        primary_host=result.final_host,
        har_path=result.har_path,
    )
    (out_dir / "domains.json").write_text(
        json.dumps(harvested.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(json.dumps(payload, indent=2, ensure_ascii=False))
    print("\nCandidate operator domains (* = likely, matches page title):")
    print(format_summary(harvested))
    if result.cloudflare:
        print(
            "NOTE: Cloudflare challenge still present after Tab x2 + Space. "
            "Retry with --headed (visible Chrome; Turnstile rejects headless most "
            "of the time) on a self-hosted Indonesian runner, or pass --no-solve-cf "
            "to inspect the raw interstitial.",
            file=sys.stderr,
        )
    return 0


def cmd_harvest(args: argparse.Namespace) -> int:
    from .crawl.harvest import format_summary, harvest_domains

    html_path = Path(args.html)
    html = (
        html_path.read_text(encoding="utf-8", errors="replace")
        if html_path.exists()
        else ""
    )
    result = harvest_domains(
        html,
        base_url=args.base_url or "",
        title=args.title or "",
        primary_host=args.primary_host or "",
        har_path=args.har,
    )
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "domains.json").write_text(
            json.dumps(result.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    print("\nTop candidates:")
    print(format_summary(result))
    return 0


def cmd_selfcheck(args: argparse.Namespace) -> int:
    claims = REPO_ROOT / "reference" / "contoh-claims.json"
    pdf = REPO_ROOT / "reference" / "contoh-submission.pdf"
    if not claims.exists():
        print(f"missing reference file: {claims}")
        return 2

    sub = _load(claims)
    issues = validate_submission(
        sub, pdf_path=pdf, claims_bytes=claims.read_bytes()
    )
    result = score_submission(sub)

    print("== validate ==")
    print(format_issues(issues))
    print("\n== score ==")
    print(format_score(result))

    expected_raw, expected_effective = 29, 20
    ok = (
        not has_errors(issues)
        and result.raw == expected_raw
        and result.effective == expected_effective
    )
    print(
        f"\nSELFCHECK: {'PASS' if ok else 'FAIL'} "
        f"(raw={result.raw}, effective={result.effective})"
    )
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="judol-hunter",
        description="Hackathon 303 — evidence pipeline for one judol domain",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="crawl + collect + build dossier for a seed")
    run.add_argument("--seed", required=True, help="bare domain, e.g. abc-slot123.xyz")
    run.add_argument(
        "--category",
        default="judol",
        choices=["judol", "penipuan", "ilegal_lain", "tidak_yakin"],
    )
    run.add_argument("--depth", type=int, default=2)
    run.add_argument("--max-pages", type=int, default=50)
    run.add_argument("--no-crawl", action="store_true", help="skip crawling")
    run.add_argument(
        "--browser",
        action="store_true",
        help="use real Chrome (Playwright) instead of the static httpx crawl",
    )
    run.add_argument(
        "--allow-empty",
        action="store_true",
        help="exit 0 instead of 2 when no evidence is collected yet",
    )
    run.add_argument(
        "--no-solve-cf",
        action="store_true",
        help="do not attempt to clear a Cloudflare challenge (Tab x2 + Space)",
    )
    run.add_argument(
        "--headed",
        action="store_true",
        help="show the browser window (Turnstile often rejects headless Chrome)",
    )
    run.add_argument("--team", help="team name (written to claims + cover)")
    run.add_argument("--contact", help="contact email/phone (written to claims + closing)")
    run.add_argument("--submission-id", help="submission id (auto-generated if omitted)")
    run.add_argument(
        "--carry-over",
        action="store_true",
        help="keep evidence from the previous run that this capture cannot reproduce",
    )
    run.add_argument(
        "--no-ai-claim",
        action="store_true",
        help=(
            "omit ai_used entirely (only if the committee confirmed the deepseek "
            "requirement is waived — playbook p14 zeroes submissions without it)"
        ),
    )
    run.set_defaults(func=cmd_run)

    init = sub.add_parser("init", help="create the per-seed workspace")
    init.add_argument("--seed", required=True)
    init.set_defaults(func=cmd_init)

    validate = sub.add_parser("validate", help="lint claims.json + dossier.pdf")
    validate.add_argument("--seed", help="use submissions/<seed>/ files")
    validate.add_argument("--claims", help="path to a claims.json")
    validate.add_argument("--pdf", help="path to a dossier PDF")
    validate.set_defaults(func=cmd_validate)

    repair = sub.add_parser(
        "repair",
        help="re-point claims.json evidence_page at the page its row really is on",
    )
    repair.add_argument("--seed", help="use submissions/<seed>/claims.json + dossier.pdf")
    repair.add_argument("--claims", help="path to a claims.json")
    repair.add_argument("--pdf", help="path to the dossier PDF (default: next to --seed)")
    repair.set_defaults(func=cmd_repair)

    score = sub.add_parser("score", help="simulate score for a claims.json")
    score.add_argument("--claims", required=True)
    score.add_argument("--operator-rank", type=int, default=1)
    score.set_defaults(func=cmd_score)

    browse = sub.add_parser(
        "browse",
        help="open a URL in real Chrome, follow redirects, save HAR + screenshot",
    )
    browse.add_argument("--url", required=True, help="full URL, e.g. https://host/path")
    browse.add_argument("--out", help="output directory")
    browse.add_argument("--mobile", action="store_true", help="emulate a mobile device")
    browse.add_argument(
        "--channel",
        default="chrome",
        help="browser channel: 'chrome' (real Google Chrome, default) or 'chromium'",
    )
    browse.add_argument(
        "--no-solve-cf",
        action="store_true",
        help="do not attempt to clear a Cloudflare challenge (Tab x2 + Space)",
    )
    browse.add_argument(
        "--headed",
        action="store_true",
        help="show the browser window (Turnstile often rejects headless Chrome)",
    )
    browse.set_defaults(func=cmd_browse)

    takedown = sub.add_parser(
        "takedown",
        help="generate ready-to-send takedown kit (.eml + form packets + index)",
    )
    takedown.add_argument("--seed", required=True)
    takedown.add_argument("--contact", help="reporter contact for templates")
    takedown.add_argument(
        "--record", help="record an item code after submitting (e.g. ACT_TICKET)"
    )
    takedown.add_argument("--ref", help="reference/ticket number for --record")
    takedown.add_argument("--note", default="", help="note for --record")
    takedown.add_argument(
        "--finalize",
        action="store_true",
        help="re-render upload/ so it includes the recorded ACT_* claims",
    )
    takedown.add_argument(
        "--recapture",
        action="store_true",
        help="with --finalize: capture the site again first (default: rebuild from stored evidence)",
    )
    takedown.add_argument("--team", help="team name for a finalized dossier")
    takedown.add_argument(
        "--submission-id", help="submission id for a finalized dossier"
    )
    takedown.set_defaults(func=cmd_takedown)

    actions = sub.add_parser(
        "actions",
        help="generate an abuse-report packet / record real ticket refs",
    )
    actions.add_argument("--seed", required=True)
    actions.add_argument(
        "--generate", action="store_true", help="generate packet (default action)"
    )
    actions.add_argument("--add", help="record an action item_code, e.g. ACT_ADUAN")
    actions.add_argument("--ref", help="reference/ticket number for --add")
    actions.add_argument("--note", default="", help="note for --add")
    actions.add_argument("--verify", action="store_true", help="check NXDOMAIN/5xx effect")
    actions.add_argument(
        "--status", action="store_true", help="show takedown progress + ACT_FULL checklist"
    )
    actions.add_argument("--contact", help="reporter contact for the template")
    actions.set_defaults(func=cmd_actions)

    harvest = sub.add_parser(
        "harvest",
        help="list candidate operator domains from a captured page.html + HAR",
    )
    harvest.add_argument("--html", required=True, help="captured page HTML")
    harvest.add_argument("--har", help="captured HAR file")
    harvest.add_argument(
        "--base-url", default="", help="base URL to resolve relative links"
    )
    harvest.add_argument("--title", default="", help="page title (brand matching)")
    harvest.add_argument("--primary-host", default="", help="seed host to exclude")
    harvest.add_argument("--out", help="directory to write domains.json")
    harvest.set_defaults(func=cmd_harvest)

    selfcheck = sub.add_parser(
        "selfcheck", help="validate + score the bundled reference example"
    )
    selfcheck.set_defaults(func=cmd_selfcheck)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
