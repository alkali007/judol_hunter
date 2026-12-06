"""Abuse-report packet builder for the ACT_* items.

Does NOT submit anything (that needs your real identity + captcha + consent).
It prepares everything so you just send and paste back the reference number:

* resolves hosting/registrar abuse contacts via RDAP
* detects Cloudflare
* summarises the collected evidence
* writes ``actions_packet.md`` + ``actions_recipients.json``
* records real ref numbers into ``actions.json`` (used by the actions collector)
"""

from __future__ import annotations

import json
import socket
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

GOV_CHANNELS = {
    "komdigi": {
        "label": "Komdigi Aduan Konten",
        "item_code": "ACT_ADUAN",
        "url": "https://aduankonten.id",
    },
    "trustpositif": {
        "label": "TrustPositif (Komdigi)",
        "item_code": "ACT_ADUAN",
        "url": "https://trustpositif.kominfo.go.id",
    },
}
CLOUDFLARE_ABUSE = "https://www.cloudflare.com/abuse"
AD_NETWORK_CONTACTS = (
    "https://adstransparency.google.com (Google Ads), "
    "https://www.facebook.com/ads/library/ (Meta)"
)
APP_STORE_CONTACT = "https://support.google.com/googleplay (report app)"

RDAP_DOMAIN = "https://rdap.org/domain/{domain}"
RDAP_IP = "https://rdap.org/ip/{ip}"


# ---------------------------------------------------------------- network bits
def _get_json(url: str) -> dict:
    try:
        import httpx

        resp = httpx.get(
            url,
            timeout=15,
            follow_redirects=True,
            headers={"Accept": "application/rdap+json, application/json"},
        )
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return {}


def _emails(entity: dict) -> list[str]:
    out: list[str] = []
    vcard = entity.get("vcardArray")
    if isinstance(vcard, list) and len(vcard) >= 2:
        for row in vcard[1]:
            if isinstance(row, list) and len(row) >= 4 and row[0] == "email":
                value = row[3]
                if isinstance(value, str) and "@" in value:
                    out.append(value.strip())
    return out


def _fn(entity: dict) -> str:
    vcard = entity.get("vcardArray")
    if isinstance(vcard, list) and len(vcard) >= 2:
        for row in vcard[1]:
            if isinstance(row, list) and len(row) >= 4 and row[0] == "fn":
                if isinstance(row[3], str):
                    return row[3].strip()
    return ""


def _collect(entities, want_roles=None):
    emails: list[str] = []
    names: list[str] = []
    for entity in entities or []:
        roles = [str(r).lower() for r in entity.get("roles", [])]
        if want_roles is None or any(r in roles for r in want_roles):
            emails += _emails(entity)
            name = _fn(entity)
            if name:
                names.append(name)
        sub_emails, sub_names = _collect(entity.get("entities"), want_roles)
        emails += sub_emails
        names += sub_names
    return emails, names


def domain_info(domain: str) -> dict:
    data = _get_json(RDAP_DOMAIN.format(domain=domain))
    registrar = ""
    reg_emails, reg_names = _collect(data.get("entities"), {"registrar"})
    if reg_names:
        registrar = reg_names[0]
    abuse, _ = _collect(data.get("entities"), {"abuse"})
    if not abuse:
        abuse = reg_emails
    return {
        "registrar": registrar or "-",
        "registrar_abuse": sorted(set(abuse)),
        "status": data.get("status", []),
    }


def ip_info(ip: str) -> dict:
    if not ip:
        return {"org": "-", "abuse": []}
    data = _get_json(RDAP_IP.format(ip=ip))
    abuse, _ = _collect(data.get("entities"), {"abuse"})
    if not abuse:
        emails, _ = _collect(data.get("entities"), None)
        abuse = emails
    return {"org": data.get("name") or "-", "abuse": sorted(set(abuse))}


def resolve_ip(domain: str) -> str:
    try:
        return socket.gethostbyname(domain)
    except Exception:
        return ""


def http_info(url: str) -> dict:
    try:
        import httpx

        resp = httpx.get(
            url, timeout=15, follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; JudolHunter/0.1)"},
        )
        headers = {k.lower(): v for k, v in resp.headers.items()}
        server = headers.get("server", "")
        return {
            "status": resp.status_code,
            "server": server,
            "cf_ray": headers.get("cf-ray", ""),
            "cloudflare": bool(headers.get("cf-ray") or "cloudflare" in server.lower()),
        }
    except Exception:
        return {"status": None, "server": "", "cf_ray": "", "cloudflare": False}


# ---------------------------------------------------------------- packet build
def _load_json(path: Path, default):
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _evidence_summary(workspace) -> list[str]:
    rows = _load_json(workspace.evidence_path, [])
    lines: list[str] = []
    for ev in rows:
        code = ev.get("item_code", "?")
        summary = ev.get("summary", "")
        lines.append(f"- {code}: {summary}")
    return lines


def build_packet(workspace, seed: str, *, contact: str | None = None) -> Path:
    browser = _load_json(workspace.base / "browser.json", {})
    domains = _load_json(workspace.base / "domains.json", {})
    final_url = browser.get("final_url") or f"https://{seed}/"
    title = browser.get("title") or "-"

    ip = resolve_ip(urlparse(final_url).hostname or seed)
    d_info = domain_info(seed)
    ip_info_data = ip_info(ip)
    http = http_info(final_url)

    rails: list[dict] = []
    if ip_info_data["abuse"]:
        rails.append(
            {
                "rail": "abuse_hosting",
                "item_code": "ACT_TICKET",
                "target": f"hosting ({ip_info_data['org']}, {ip or '-'})",
                "contact": ", ".join(ip_info_data["abuse"]),
            }
        )
    if d_info["registrar_abuse"]:
        rails.append(
            {
                "rail": "abuse_registrar",
                "item_code": "ACT_TICKET",
                "target": f"registrar ({d_info['registrar']})",
                "contact": ", ".join(d_info["registrar_abuse"]),
            }
        )
    if http.get("cloudflare"):
        rails.append(
            {
                "rail": "cloudflare",
                "item_code": "ACT_TICKET",
                "target": "Cloudflare abuse",
                "contact": CLOUDFLARE_ABUSE,
            }
        )
    for key, chan in GOV_CHANNELS.items():
        rails.append(
            {
                "rail": key,
                "item_code": chan["item_code"],
                "target": chan["label"],
                "contact": chan["url"],
            }
        )

    # Payment-gateway rail from harvested payment hosts. This rail is an abuse
    # *email to the payment host's registrar*, i.e. a ticket — not a completed
    # removal. ACT_AD is JURI-scored as "iklan dicabut / app di-remove", so
    # claiming it here would be a false claim; ``takedown.plan`` already uses
    # ACT_TICKET for the same rail.
    for cand in domains.get("candidates", []):
        if cand.get("role") != "payment":
            continue
        host = cand.get("host") or cand.get("registrable")
        abuse: list[str] = []
        try:
            abuse = domain_info(cand.get("registrable") or host)["registrar_abuse"]
        except Exception:
            abuse = []
        rails.append(
            {
                "rail": "payment_gateway",
                "item_code": "ACT_TICKET",
                "target": f"payment gateway suspend ({host})",
                "contact": ", ".join(abuse)
                or f"https://{host}/ (cari support/abuse)",
            }
        )

    codes = {ev.get("item_code") for ev in _load_json(workspace.evidence_path, [])}
    if codes & {"ADS_NETWORK", "ADS_AUDIT"}:
        rails.append(
            {
                "rail": "ad_network",
                "item_code": "ACT_AD",
                "target": "Ad network — cabut iklan",
                "contact": AD_NETWORK_CONTACTS,
            }
        )
    if "ADS_STORE" in codes:
        rails.append(
            {
                "rail": "app_store",
                "item_code": "ACT_AD",
                "target": "App store — hapus APK/aplikasi",
                "contact": APP_STORE_CONTACT,
            }
        )

    operators = [
        c.get("host") for c in domains.get("candidates", []) if c.get("role") == "operator"
    ]
    evidence_lines = _evidence_summary(workspace) or ["- (belum ada evidence.json; jalankan run dulu)"]

    generated = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    payload = {
        "seed": seed,
        "final_url": final_url,
        "title": title,
        "ip": ip,
        "registrar": d_info["registrar"],
        "cloudflare": http.get("cloudflare", False),
        "generated": generated,
        "operators": operators,
        "rails": rails,
    }
    (workspace.base / "actions_recipients.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    msg_id = (
        "Yth. Tim Abuse,\n\n"
        f"Saya melaporkan domain {seed} ({final_url}) yang menyajikan judi online "
        "(judol) untuk pengguna Indonesia.\n\n"
        f"Judul halaman: {title}\n"
        f"Instrumen pembayaran: lihat evidence di lampiran.\n"
        f"Domain operator terkait: {', '.join(operators) or '-'}\n\n"
        "Bukti (screenshot/HAR/HTML) terlampir. Mohon lakukan peninjauan dan "
        "penangguhan sesuai kebijakan Anda, serta pertahankan log.\n\n"
        f"Kontak pelapor: {contact or '-'}\n"
        f"Referensi (diisi setelah submit): __________________\n"
    )
    msg_en = (
        "Dear Abuse Team,\n\n"
        f"I am reporting {seed} ({final_url}) for hosting illegal online gambling "
        "targeting Indonesian users.\n\n"
        f"Page title: {title}\n"
        f"Related operator domains: {', '.join(operators) or '-'}\n\n"
        "Evidence (HAR/screenshots/HTML) attached. Please review and suspend per "
        "your policy and retain logs.\n\n"
        f"Reporter contact: {contact or '-'}\n"
    )

    lines = [
        f"# Paket Laporan Abuse — {seed}",
        "",
        f"Digenerate: {generated}",
        f"Final URL: {final_url}",
        f"Judul: {title}",
        f"IP: {ip or '-'}",
        f"Registrar: {d_info['registrar']}",
        f"Cloudflare: {'ya' if http.get('cloudflare') else 'tidak'}",
        "",
        "## Ringkasan bukti",
        *evidence_lines,
        "",
        "## Penerima laporan (pilih minimal 2 jalur untuk ACT_MULTIRAIL)",
    ]
    for idx, rail in enumerate(rails, 1):
        lines.append(
            f"{idx}. [{rail['item_code']}] {rail['target']} — {rail['contact']}"
        )
    lines += [
        "",
        "## Langkah (step by step)",
        "1. Cek evidence/score: file `claims.json` + `dossier.pdf` di folder `upload/`.",
        "2. Kirim laporan ke **Komdigi Aduan Konten** (paling relevan untuk judol).",
        "   - Buka https://aduankonten.id, isi URL/final URL, unggah bukti.",
        "   - Simpan **nomor aduan** yang muncul.",
        "3. Kirim laporan abuse ke **hosting** dan/atau **registrar** (email di atas).",
        "   - Subjek: `Abuse report — illegal gambling — {seed}`.",
        "   - Lampirkan screenshot + HAR + dossier.pdf.",
        "   - Simpan **ticket number** balasan.",
        "4. (Opsional) Lapor ke **Cloudflare abuse** dan/atau **payment gateway**.",
        "5. Catat nomor yang didapat:",
        "   ```",
        "   python -m app actions --seed {seed} --add ACT_ADUAN --ref <nomor_aduan> --note \"Komdigi\"",
        "   python -m app actions --seed {seed} --add ACT_TICKET --ref <ticket> --note \"hosting\"",
        "   ```",
        "6. (Opsional) Kirim update submission di situs dengan claims yang sama.",
        "",
        "",
        "## Rencana takedown & milestone",
        "- Target 5 poin: aktifkan **minimal 2 jalur** sekaligus (Komdigi + hosting/registrar).",
        "- Situs turun (NXDOMAIN/5xx permanen) → `python -m app actions --seed {seed} --verify` → ACT_NXDOMAIN (5).",
        "- PG suspend / iklan dicabut / app di-remove → ACT_AD (5).",
        "- Diblokir dari jaringan Indonesia → ACT_BLOCK (5).",
        f"- ACT_FULL: KLASTER_10={'ya' if 'KLASTER_10' in codes else 'belum'}, "
        f"payment rail={'ya' if any(c.startswith('PAY_') for c in codes) else 'belum'}, "
        f"dossier={'ada' if workspace.dossier_path.exists() else 'belum'}, "
        f"payment-gateway={'terdeteksi' if any(r['rail'] == 'payment_gateway' for r in rails) else 'belum terdeteksi'}.",
        f"- Domain operator terdeteksi: {len(operators)}.",
        "- Ingat: hanya milestone tindakan tertinggi yang dihitung.",
        "",
        "## Template laporan (Indonesia)",
        "```",
        msg_id.strip(),
        "```",
        "",
        "## Template laporan (English)",
        "```",
        msg_en.strip(),
        "```",
    ]
    # seed substituted in the code fences
    text = "\n".join(lines).replace("{seed}", seed)
    packet = workspace.base / "actions_packet.md"
    packet.write_text(text, encoding="utf-8")
    return packet


def _append_ledger(seed: str, item_code: str, ref_id: str, note: str) -> Path:
    """Keep the ticket numbers in a git-tracked file, not only in the workspace.

    ``submissions/`` is gitignored, so a deleted workspace used to mean the
    real reference numbers (the only thing that makes ``ACT_*`` valid) were
    gone forever. The ledger is append-only and lives next to the code.
    """
    ledger = Path(__file__).resolve().parents[1] / "REPORT_LOG.md"
    header = (
        "# Ledger laporan (ref ID asli)\n\n"
        "Setiap baris = satu laporan yang benar-benar dikirim manusia.\n"
        "Jangan diisi kalau belum ada nomor tiket/aduan.\n\n"
        "| waktu | seed | item | ref | catatan |\n"
        "| --- | --- | --- | --- | --- |\n"
    )
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %z")
    row = f"| {stamp} | {seed} | {item_code} | {ref_id} | {note or '-'} |\n"
    if ledger.exists():
        existing = ledger.read_text(encoding="utf-8")
        if f"| {ref_id} |" in existing:
            return ledger  # sudah tercatat, jangan dobel
    if not ledger.exists():
        ledger.write_text(header + row, encoding="utf-8")
        return ledger
    with ledger.open("a", encoding="utf-8") as fh:
        fh.write(row)
    return ledger


def add_action(workspace, item_code: str, ref_id: str, note: str = "") -> Path:
    path = workspace.base / "actions.json"
    rows = _load_json(path, [])
    if not isinstance(rows, list):
        rows = []
    if not any(
        isinstance(r, dict) and r.get("item_code") == item_code and r.get("ref_id") == ref_id
        for r in rows
    ):
        rows.append({"item_code": item_code, "ref_id": ref_id, "note": note})
    workspace.base.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    _append_ledger(workspace.seed, item_code, ref_id, note)
    return path


def verify(workspace, seed: str, url: str | None = None) -> int:
    """Best-effort effect check for ACT_NXDOMAIN / ACT_BLOCK."""
    target = url or f"https://{seed}/"
    host = urlparse(target).hostname or seed
    ip = resolve_ip(host)
    if not ip:
        print(f"[ACT_NXDOMAIN?] {host} tidak resolve (NXDOMAIN?) — cek manual dari jaringan ID.")
        return 0
    http = http_info(target)
    status = http.get("status")
    print(f"{host} -> {ip}, HTTP {status}, server={http.get('server') or '-'}")
    if status and status >= 500:
        print("[ACT_NXDOMAIN?] 5xx — jika permanen setelah tindakan, klaim ACT_NXDOMAIN.")
    else:
        print("Situs masih aktif. ACT_BLOCK butuh verifikasi dari jaringan Indonesia.")
    return 0


def status_summary(workspace, seed: str | None = None) -> dict:
    rows = _load_json(workspace.base / "actions.json", [])
    recorded = [r for r in rows if isinstance(r, dict)]
    codes = {ev.get("item_code") for ev in _load_json(workspace.evidence_path, [])}
    domains = _load_json(workspace.base / "domains.json", {})
    operators = [
        c.get("host")
        for c in domains.get("candidates", [])
        if c.get("role") == "operator"
    ]
    payment_hosts = [
        c.get("host")
        for c in domains.get("candidates", [])
        if c.get("role") == "payment"
    ]

    best = 0
    best_label = "-"

    def bump(points: int, label: str) -> None:
        nonlocal best, best_label
        if points > best:
            best, best_label = points, label

    for row in recorded:
        code = row.get("item_code")
        if code == "ACT_FULL":
            bump(5, "ACT_FULL")
        elif code in ("ACT_MULTIRAIL", "ACT_AD", "ACT_NXDOMAIN", "ACT_BLOCK"):
            bump(5, code)
        elif code == "ACT_ACK":
            bump(4, code)
        elif code in ("ACT_TICKET", "ACT_ADUAN"):
            bump(3, code)

    rail_codes = [
        r.get("item_code")
        for r in recorded
        if r.get("item_code") in ("ACT_TICKET", "ACT_ADUAN")
    ]
    if len(rail_codes) >= 2 and best < 5:
        bump(5, "ACT_MULTIRAIL (>=2 rail tercatat)")

    takedowns = [
        r
        for r in recorded
        if r.get("item_code") in ("ACT_AD", "ACT_NXDOMAIN", "ACT_BLOCK", "ACT_MULTIRAIL")
    ]
    has_payment_rail = any(c.startswith("PAY_") for c in codes)
    has_cluster10 = "KLASTER_10" in codes
    dossier = workspace.dossier_path.exists()

    return {
        "seed": seed,
        "recorded": recorded,
        "evidence_codes": sorted(codes),
        "operators": operators,
        "payment_hosts": payment_hosts,
        "best_milestone": best,
        "best_label": best_label,
        "has_payment_rail": has_payment_rail,
        "has_cluster10": has_cluster10,
        "dossier": dossier,
        "takedown_count": len(takedowns),
        "full_ready": has_cluster10 and has_payment_rail and len(takedowns) >= 2 and dossier,
    }


def format_status(status: dict) -> str:
    recorded = ", ".join(
        f"{r.get('item_code')}={r.get('ref_id')}" for r in status["recorded"]
    ) or "-"
    lines = [
        f"seed: {status.get('seed') or '-'}",
        f"best action milestone: {status['best_milestone']} ({status['best_label']})",
        f"recorded actions: {recorded}",
        f"operators detected: {len(status['operators'])} -> "
        + (", ".join(status["operators"]) or "-"),
        f"payment hosts: " + (", ".join(status["payment_hosts"]) or "-"),
        "ACT_FULL checklist:",
        f"  [{'x' if status['has_cluster10'] else ' '}] KLASTER_10",
        f"  [{'x' if status['has_payment_rail'] else ' '}] payment rail",
        f"  [{'x' if status['dossier'] else ' '}] dossier reproducible",
        f"  [{'x' if status['takedown_count'] >= 2 else ' '}] >=2 takedown "
        f"({status['takedown_count']})",
        f"  [{'x' if status['full_ready'] else ' '}] ACT_FULL siap",
        "",
        "Next: file Komdigi + hosting rails, then record with "
        "`actions --add <CODE> --ref <num>`.",
    ]
    return "\n".join(lines)
