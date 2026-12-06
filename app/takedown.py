"""Takedown kit automation.

Everything is prepared so the human only *submits* and *copies the ticket
number* — we never auto-submit (needs real identity, captcha, consent).

Outputs under ``submissions/<seed>/takedown/``:

* ``email_<rail>.eml``   — ready-to-send email with dossier/screenshot/HAR attached
* ``form_<rail>.json``   — exact field values for a web form (Komdigi, CF, ad, app)
* ``form_<rail>.md``     — step-by-step with the values to paste
* ``plan.json``          — machine-readable rail plan
* ``INDEX.md``           — ordered plan + record/finalize commands
"""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict, dataclass
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlparse

from .report import (
    AD_NETWORK_CONTACTS,
    APP_STORE_CONTACT,
    CLOUDFLARE_ABUSE,
    GOV_CHANNELS,
    _load_json,
    build_packet,
    domain_info,
    http_info,
    ip_info,
    resolve_ip,
)


@dataclass
class Rail:
    rail: str
    item_code: str
    kind: str  # "email" | "form"
    target: str
    contact: str
    url: str
    purpose: str


def build_rails(workspace, seed: str) -> list[Rail]:
    browser = _load_json(workspace.base / "browser.json", {})
    domains = _load_json(workspace.base / "domains.json", {})
    final_url = browser.get("final_url") or f"https://{seed}/"
    ip = resolve_ip(urlparse(final_url).hostname or seed)
    d_info = domain_info(seed)
    ip_info_data = ip_info(ip)
    http = http_info(final_url)

    rails: list[Rail] = []
    if ip_info_data["abuse"]:
        rails.append(
            Rail("abuse_hosting", "ACT_TICKET", "email",
                 f"hosting ({ip_info_data['org']})", ip_info_data["abuse"][0], "",
                 "Hentikan hosting situs judi")
        )
    if d_info["registrar_abuse"]:
        rails.append(
            Rail("abuse_registrar", "ACT_TICKET", "email",
                 f"registrar ({d_info['registrar']})", d_info["registrar_abuse"][0], "",
                 "Suspend domain")
        )
    if http.get("cloudflare"):
        rails.append(
            Rail("cloudflare", "ACT_TICKET", "form", "Cloudflare abuse",
                 CLOUDFLARE_ABUSE, CLOUDFLARE_ABUSE, "Lapor konten judi")
        )
    for key, chan in GOV_CHANNELS.items():
        rails.append(
            Rail(key, chan["item_code"], "form", chan["label"],
                 chan["url"], chan["url"], "Blokir via Komdigi/TrustPositif")
        )

    for cand in domains.get("candidates", []):
        if cand.get("role") != "payment":
            continue
        host = cand.get("host") or cand.get("registrable")
        abuse: list[str] = []
        try:
            abuse = domain_info(cand.get("registrable") or host)["registrar_abuse"]
        except Exception:
            abuse = []
        if abuse:
            rails.append(
                Rail("payment_gateway", "ACT_TICKET", "email",
                     f"registrar domain pembayaran ({host})", abuse[0], "",
                     "Suspend domain pembayaran / rekening judi")
            )
        else:
            rails.append(
                Rail("payment_gateway", "ACT_TICKET", "form",
                     f"payment gateway ({host})", f"https://{host}/",
                     f"https://{host}/", "Lapor merchant judi ke gateway")
            )

    codes = {ev.get("item_code") for ev in _load_json(workspace.evidence_path, [])}
    if codes & {"ADS_NETWORK", "ADS_AUDIT"}:
        rails.append(
            Rail("ad_network", "ACT_AD", "form", "Ad network (Google/Meta)",
                 AD_NETWORK_CONTACTS, "https://adstransparency.google.com",
                 "Cabut iklan judi (efek = ACT_AD)")
        )
    if "ADS_STORE" in codes:
        rails.append(
            Rail("app_store", "ACT_AD", "form", "App store (Play)",
                 APP_STORE_CONTACT, APP_STORE_CONTACT,
                 "Hapus aplikasi judi (efek = ACT_AD)")
        )
    return rails


def _first_file(base: Path, *relative: str) -> Path | None:
    for rel in relative:
        candidate = base / rel
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return None


def _largest_file(base: Path, pattern: str) -> Path | None:
    try:
        found = [p for p in base.rglob(pattern) if p.is_file()]
    except OSError:
        return None
    if not found:
        return None
    try:
        return max(found, key=lambda p: p.stat().st_size)
    except OSError:
        return found[0]


def _attachment_paths(workspace) -> dict[str, Path | None]:
    """Locate the proof files, wherever they happen to be.

    A freshly captured workspace keeps ``dossier.pdf`` at the top and the
    capture under ``raw/``; a re-downloaded CI artifact or the ``upload/`` pair
    looks different. The kit must work in both cases instead of silently
    sending reports without evidence.
    """
    base = workspace.base
    return {
        "dossier.pdf": _first_file(base, "dossier.pdf", "upload/dossier.pdf")
        or _largest_file(base, "dossier.pdf"),
        "screenshot.png": _first_file(
            base, "raw/screenshot.png", "screenshot.png", "upload/screenshot.png"
        )
        or _largest_file(base, "*.png"),
        "capture.har": _first_file(base, "raw/capture.har")
        or _largest_file(base, "*.har"),
    }


def _attachments(
    workspace, *, max_bytes: int = 20 * 1024 * 1024, include_har: bool = False
) -> list[tuple[str, bytes, str, str]]:
    kinds = {
        "dossier.pdf": ("application", "pdf"),
        "screenshot.png": ("image", "png"),
        "capture.har": ("application", "json"),
    }
    paths = _attachment_paths(workspace)
    out: list[tuple[str, bytes, str, str]] = []
    total = 0
    for name, (maintype, subtype) in kinds.items():
        if name == "capture.har" and not include_har:
            continue  # usually ~10MB; too big for email — share via link instead
        path = paths.get(name)
        if path is None:
            continue
        try:
            data = path.read_bytes()
        except Exception:
            continue
        if total + len(data) > max_bytes:
            continue
        out.append((name, data, maintype, subtype))
        total += len(data)
    return out


def _ctx(workspace, seed):
    browser = _load_json(workspace.base / "browser.json", {})
    domains = _load_json(workspace.base / "domains.json", {})
    final_url = browser.get("final_url") or f"https://{seed}/"
    title = browser.get("title") or "-"
    operators = [c.get("host") for c in domains.get("candidates", [])
                 if c.get("role") == "operator"]
    return final_url, title, operators


def _body(seed, final_url, title, operators, contact, *, english=False) -> str:
    if english:
        return (
            "Dear Abuse Team,\n\n"
            f"I am reporting {seed} ({final_url}) for hosting illegal online gambling "
            "targeting Indonesian users.\n\n"
            f"Page title: {title}\n"
            f"Related operator domains: {', '.join(operators) or '-'}\n\n"
            "Evidence (HAR/screenshots/dossier) attached. Please review, suspend per "
            "your policy, and retain logs.\n\n"
            f"Reporter contact: {contact or '-'}\n"
        )
    return (
        "Yth. Tim Abuse,\n\n"
        f"Saya melaporkan domain {seed} ({final_url}) yang menyajikan judi online "
        "untuk pengguna Indonesia.\n\n"
        f"Judul halaman: {title}\n"
        f"Domain operator terkait: {', '.join(operators) or '-'}\n\n"
        "Bukti (dossier/screenshot/HAR) terlampir. Mohon tinjau, hentikan sesuai "
        "kebijakan, dan pertahankan log.\n\n"
        f"Kontak pelapor: {contact or '-'}\n"
    )


def _write_email(path: Path, rail: Rail, body: str, workspace) -> None:
    msg = EmailMessage()
    msg["To"] = rail.contact
    msg["Subject"] = f"Abuse report — illegal online gambling — {workspace.seed}"
    msg.set_content(body)
    for name, data, maintype, subtype in _attachments(workspace):
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    path.write_bytes(bytes(msg))


def _write_form_kit(out: Path, rail: Rail, ctx: dict) -> None:
    final_url, title, operators = ctx["final_url"], ctx["title"], ctx["operators"]
    fields = {
        "url_target": final_url,
        "judul": title,
        "kategori": "Judi online / illegal online gambling",
        "domain_operator": ", ".join(operators) or "-",
        "kontak_pelapor": ctx["contact"] or "-",
        "deskripsi": (
            f"Situs {final_url} menyajikan judi online untuk pengguna Indonesia "
            f"(judul: {title}). Domain operator terkait: "
            f"{', '.join(operators) or '-'}."
        ),
    }
    (out / f"form_{rail.rail}.json").write_text(
        json.dumps(
            {
                "rail": rail.rail,
                "item_code": rail.item_code,
                "target": rail.target,
                "open_url": rail.url,
                "fields": fields,
                "lampiran": ctx.get("lampiran", []),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    md = [
        f"# Form: {rail.target}",
        "",
        f"Buka: {rail.url}",
        "",
        "Isi field berikut:",
        *[f"- **{k}**: {v}" for k, v in fields.items()],
        "",
        "Lampirkan: "
        + (", ".join(f"`{n}`" for n in ctx.get("lampiran", [])) or "(belum ada file bukti)")
        + ".",
        "",
        f"Setelah submit, catat: `python -m app takedown --seed {ctx['seed']} "
        f"--record {rail.item_code} --ref <nomor>`",
    ]
    (out / f"form_{rail.rail}.md").write_text("\n".join(md), encoding="utf-8")


def build_all(workspace, seed: str, *, contact: str | None = None) -> Path:
    out = workspace.base / "takedown"
    out.mkdir(parents=True, exist_ok=True)

    # human-readable packet (recipients + templates) still useful
    try:
        build_packet(workspace, seed, contact=contact)
    except Exception:
        pass

    rails = build_rails(workspace, seed)
    final_url, title, operators = _ctx(workspace, seed)
    attach_paths = _attachment_paths(workspace)
    missing = [name for name, path in attach_paths.items() if path is None]
    have = [name for name, path in attach_paths.items() if path is not None]
    print(f"takedown: lampiran siap -> {', '.join(have) or '(tidak ada)'}")
    if missing:
        print(
            "takedown: belum ketemu "
            + ", ".join(missing)
            + " — dossier.pdf paling penting; taruh di "
            + str(workspace.base)
            + " atau "
            + str(workspace.base / "upload")
        )

    ctx = {
        "seed": seed,
        "final_url": final_url,
        "title": title,
        "operators": operators,
        "contact": contact,
        "lampiran": have,
    }

    for rail in rails:
        if rail.kind == "email":
            body = _body(seed, final_url, title, operators, contact)
            _write_email(out / f"email_{rail.rail}.eml", rail, body, workspace)
        else:
            _write_form_kit(out, rail, ctx)

    (out / "plan.json").write_text(
        json.dumps(
            {
                "seed": seed,
                "final_url": final_url,
                "title": title,
                "contact": contact,
                "rails": [asdict(r) for r in rails],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    idx = [
        f"# Takedown kit — {seed}",
        "",
        f"Final URL: {final_url}",
        f"Judul: {title}",
        "",
        "## Urutan yang disarankan (2 jalur = ACT_MULTIRAIL 5)",
        "1. **Komdigi Aduan** (form) → catat sebagai `ACT_ADUAN`",
        "2. **Hosting** atau **Registrar** (email `.eml`) → catat sebagai `ACT_TICKET`",
        "3. (opsional) Cloudflare / TrustPositif / payment gateway → `ACT_TICKET`",
        "4. (efek) iklan dicabut / app di-remove → `ACT_AD`",
        "",
        "> Untuk setiap jalur simpan `ref_id`-nya: nomor tiket/aduan **dan** screenshot",
        "> halaman konfirmasi. Tanpa `ref_id` asli, item `ACT_*` tidak sah.",
        "",
        "## Jalur",
    ]
    for rail in rails:
        if rail.kind == "email":
            where = f"email → `email_{rail.rail}.eml` (To: {rail.contact})"
        else:
            where = f"form → `form_{rail.rail}.md` ({rail.url})"
        idx.append(f"- [{rail.item_code}] {rail.target}: {where}")
    idx += ["", "## Lampiran yang ikut terkirim"]
    for name in ("dossier.pdf", "screenshot.png", "capture.har"):
        path = attach_paths.get(name)
        if path is None:
            idx.append(f"- `{name}` — **belum ada** di workspace")
            continue
        try:
            rel = path.relative_to(workspace.base)
        except ValueError:
            rel = path
        idx.append(f"- `{name}` — `{rel}` ({path.stat().st_size // 1024} KB)")
    idx += [
        "",
        "> `.eml` melampirkan `dossier.pdf` + `screenshot.png`. `capture.har` tidak "
        "dilampirkan (besar); unggah ke Drive dan sertakan tautan bila diminta.",
        "",
        "## Setelah submit (catat nomor asli)",
        "```",
        f"python -m app takedown --seed {seed} --record ACT_ADUAN --ref <nomor_aduan> --note komdigi",
        f"python -m app takedown --seed {seed} --record ACT_TICKET --ref <ticket> --note hosting",
        "```",
        "",
        "## Finalisasi (embed ACT_* ke claims + dossier)",
        "```",
        f"python -m app takedown --seed {seed} --finalize",
        "```",
        "`--finalize` me-render ulang `upload/` dari bukti yang sudah tersimpan",
        "(tanpa crawl ulang), menambahkan item `ACT_*`, mengukur ulang setiap",
        "`evidence_page` dari PDF hasil render, dan mempertahankan team/submission_id",
        "yang sudah diunggah. Salinan `upload/` sebelumnya: `upload-prev/<stamp>/`.",
    ]
    index = out / "INDEX.md"
    index.write_text("\n".join(idx), encoding="utf-8")
    return index


def finalize(
    seed: str,
    *,
    contact: str | None = None,
    team: str | None = None,
    submission_id: str | None = None,
    recapture: bool = False,
) -> int:
    """Re-render ``upload/`` with the recorded ACT_* items (no re-crawl).

    Default is a **local rebuild**: stored ``evidence.json`` + ``browser.json`` +
    ``raw/`` are re-rendered, ``actions.json`` is folded in, and every
    ``evidence_page`` is measured again from the produced PDF. That means

    * the dossier cannot get worse because the site started answering 403,
    * identity (team, SUB-id, category, contact) and the operator list are
      carried over from the existing ``claims.json``, so the update matches the
      submission that is already on imphnen.dev,
    * the previous ``upload/`` is snapshotted to ``upload-prev/<stamp>/``.

    Pass ``recapture=True`` to capture the site again first (needs Chrome and a
    reachable target; older evidence is still carried over for any item the new
    capture cannot reproduce).
    """
    from datetime import datetime

    from .config import Settings
    from .pipeline import WIB, run
    from .store import Workspace

    workspace = Workspace(seed, Settings.from_env().submissions_dir)
    category = "judol"
    tools_override: list[str] | None = None
    cluster_override: list[str] | None = None
    ai_claim = True

    if workspace.claims_path.exists():
        previous = workspace.load_claims()
        team = team or previous.team
        submission_id = submission_id or previous.submission_id
        contact = contact or previous.contact
        category = previous.category_claim.value
        tools_override = list(previous.tools_used) or None
        cluster_override = list(previous.cluster_claim)
        ai_claim = bool(previous.ai_used)
        print(
            f"finalize: keeping identity team={team or '-'} "
            f"submission_id={submission_id or '-'} category={category} "
            f"claims={len(previous.claims)}"
        )
    else:
        print("finalize: no claims.json yet — nothing to update, running a full pass")

    # A rebuild without stored evidence would render an empty dossier and
    # overwrite a good upload/ — refuse instead of silently "succeeding".
    # (Workspaces produced before evidence.json was archived hit this.)
    if not recapture and not workspace.evidence_path.exists():
        print(
            "finalize: no evidence.json in this workspace, so there is nothing to\n"
            "          re-render. upload/ is left untouched (an empty rebuild must\n"
            "          never replace a good dossier).\n"
            "          Rebuild the evidence first, e.g.\n"
            f"            python -m app run --seed {seed} --browser\n"
            "          or re-capture and finalize in one step: --finalize --recapture"
        )
        return 3

    upload = workspace.base / "upload"
    if upload.exists():
        stamp = datetime.now(WIB).strftime("%Y%m%d-%H%M%S")
        backup = workspace.base / "upload-prev" / stamp
        try:
            shutil.copytree(upload, backup)
            print(f"finalize: snapshot of the previous upload -> {backup}")
        except Exception as exc:  # noqa: BLE001 - backup is best-effort
            print(f"finalize: could not snapshot upload/ ({exc})")

    if recapture:
        return run(
            seed,
            category,
            use_browser=True,
            allow_empty=True,
            contact=contact,
            team=team,
            submission_id=submission_id,
            carry_over=True,
            cluster_override=cluster_override,
            ai_claim=ai_claim,
        )

    return run(
        seed,
        category,
        reuse_capture=True,
        allow_empty=True,
        contact=contact,
        team=team,
        submission_id=submission_id,
        cluster_override=cluster_override,
        tools_override=tools_override,
        ai_claim=ai_claim,
    )
