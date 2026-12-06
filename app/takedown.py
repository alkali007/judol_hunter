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
                     f"payment gateway ({host})", abuse[0], "",
                     "Suspend merchant/rekening judi")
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


def _attachments(
    workspace, *, max_bytes: int = 20 * 1024 * 1024, include_har: bool = False
) -> list[tuple[str, bytes, str, str]]:
    items = [
        ("dossier.pdf", workspace.dossier_path, "application", "pdf"),
        ("screenshot.png", workspace.raw / "screenshot.png", "image", "png"),
        ("capture.har", workspace.raw / "capture.har", "application", "json"),
    ]
    out: list[tuple[str, bytes, str, str]] = []
    total = 0
    for name, path, maintype, subtype in items:
        if name == "capture.har" and not include_har:
            continue  # usually ~10MB; too big for email — share via link instead
        try:
            if not path.exists():
                continue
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
                "lampiran": ["dossier.pdf", "screenshot.png", "capture.har"],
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
        "Lampirkan: `dossier.pdf`, `screenshot.png`, `capture.har`.",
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
    ctx = {
        "seed": seed,
        "final_url": final_url,
        "title": title,
        "operators": operators,
        "contact": contact,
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
        "## Urutan yang disarankan (target 2 jalur = ACT_MULTIRAIL 5)",
        "1. **Komdigi Aduan** (form) → ACT_ADUAN",
        "2. **Hosting** atau **Registrar** (email `.eml`) → ACT_TICKET",
        "3. (efek) **Payment gateway** suspend / **iklan dicabut** / **app di-remove** → ACT_AD",
        "",
        "## Jalur",
    ]
    for rail in rails:
        if rail.kind == "email":
            where = f"email → `email_{rail.rail}.eml` (To: {rail.contact})"
        else:
            where = f"form → `form_{rail.rail}.md` ({rail.url})"
        idx.append(f"- [{rail.item_code}] {rail.target}: {where}")
    idx += [
        "",
        "> `.eml` melampirkan `dossier.pdf` + `screenshot.png`. `capture.har` tidak "
        "dilampirkan (besar); unggah ke Drive dan sertakan tautan bila diminta.",
        "",
        "## Setelah submit (catat nomor)",
        "```",
        f"python -m app takedown --seed {seed} --record ACT_ADUAN --ref <nomor_aduan> --note komdigi",
        f"python -m app takedown --seed {seed} --record ACT_TICKET --ref <ticket> --note hosting",
        "```",
        "",
        "## Finalisasi (embed ACT_* ke claims + dossier)",
        "```",
        f"python -m app takedown --seed {seed} --finalize",
        "```",
        "`--finalize` menjalankan ulang pipeline sehingga `upload/claims.json` + "
        "`upload/dossier.pdf` memuat item tindakan.",
    ]
    index = out / "INDEX.md"
    index.write_text("\n".join(idx), encoding="utf-8")
    return index


def finalize(seed: str, *, contact: str | None = None) -> int:
    from .pipeline import run

    return run(
        seed,
        use_browser=True,
        allow_empty=True,
        contact=contact,
    )
