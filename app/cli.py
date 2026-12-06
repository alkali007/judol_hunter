"""Command-line interface: ``python -m app <command>``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import REPO_ROOT, Settings
from .models import Submission
from .score import format_score, score_submission
from .store import Workspace
from .validate import format_issues, has_errors, validate_submission


def _load(path: str | Path) -> Submission:
    return Submission.model_validate_json(Path(path).read_text(encoding="utf-8"))


def cmd_run(args: argparse.Namespace) -> int:
    from .pipeline import run

    return run(
        args.seed,
        args.category,
        depth=args.depth,
        max_pages=args.max_pages,
        do_crawl=not args.no_crawl,
        use_browser=args.browser,
        allow_empty=args.allow_empty,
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


def cmd_score(args: argparse.Namespace) -> int:
    sub = _load(args.claims)
    result = score_submission(sub, operator_rank=args.operator_rank)
    print(format_score(result))
    return 0


def cmd_browse(args: argparse.Namespace) -> int:
    from .crawl.browser import capture

    settings = Settings.from_env()
    if args.out:
        out_dir = Path(args.out)
    else:
        slug = "".join(
            c if (c.isalnum() or c in "._-") else "_" for c in args.url
        )
        out_dir = settings.submissions_dir / "_browse" / slug

    result = capture(
        args.url, out_dir=out_dir, mobile=args.mobile, channel=args.channel
    )
    payload = result.to_dict()
    (Path(out_dir) / "browser.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    if result.cloudflare:
        print(
            "NOTE: Cloudflare challenge detected; headless Chrome may be blocked. "
            "Try a self-hosted Indonesian runner.",
            file=sys.stderr,
        )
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
    run.set_defaults(func=cmd_run)

    init = sub.add_parser("init", help="create the per-seed workspace")
    init.add_argument("--seed", required=True)
    init.set_defaults(func=cmd_init)

    validate = sub.add_parser("validate", help="lint claims.json + dossier.pdf")
    validate.add_argument("--seed", help="use submissions/<seed>/ files")
    validate.add_argument("--claims", help="path to a claims.json")
    validate.add_argument("--pdf", help="path to a dossier PDF")
    validate.set_defaults(func=cmd_validate)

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
    browse.set_defaults(func=cmd_browse)

    selfcheck = sub.add_parser(
        "selfcheck", help="validate + score the bundled reference example"
    )
    selfcheck.set_defaults(func=cmd_selfcheck)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
