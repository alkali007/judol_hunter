"""Passive infrastructure discovery — our own replacement for crt.sh/urlscan.io.

Earlier versions *listed* ``crt.sh`` and ``urlscan.io`` in ``tools_used``
without ever calling them (a false claim in the submission). This module
implements locally what those two services were used for:

* **crt.sh** (certificate transparency) — the certificate's SAN list reveals
  which other hostnames share the same certificate. :func:`tls_certificate`
  reads it from our own TLS handshake, so the target host is the only party
  that learns we looked (no third-party scanner, no API key).
* **urlscan.io** (public scan record) — :func:`scan_record` builds an
  equivalent record from the real-Chrome capture + HAR we already keep:
  final URL, redirect chain, IP, server header, TLS identity, artefact sizes.

Everything is best-effort and never raises: a closed port or an invalid
certificate chain returns partial data, and the failure reason is kept as
evidence in itself.
"""

from __future__ import annotations

import hashlib
import socket
import ssl
from datetime import datetime, timezone
from pathlib import Path

from ..crawl.harvest import is_denied_host, registrable

SAN_LIMIT = 40


def _short(exc: BaseException) -> str:
    text = str(exc) or exc.__class__.__name__
    return " ".join(text.split())[:160]


def _common_name(entity, *preferred: str) -> str:
    """First RDN value among ``preferred`` (e.g. organizationName), else CN."""
    wanted = preferred or ("commonName",)
    found: dict[str, str] = {}
    for rdn in entity or ():
        for key, value in rdn:
            found.setdefault(key, str(value))
    for key in wanted:
        if found.get(key):
            return found[key]
    return found.get("commonName", "")


def _iso(cert_time: str) -> tuple[str, int | None]:
    """``'Feb 25 15:03:41 2027 GMT'`` -> (ISO date, days from today)."""
    if not cert_time:
        return "-", None
    try:
        stamp = ssl.cert_time_to_seconds(cert_time)
    except Exception:  # noqa: BLE001 - certificate time formats vary
        return cert_time, None
    moment = datetime.fromtimestamp(stamp, tz=timezone.utc)
    days = int((moment - datetime.now(timezone.utc)).total_seconds() // 86400)
    return moment.date().isoformat(), days


def _sans(cert: dict) -> list[str]:
    names: list[str] = []
    for kind, value in cert.get("subjectAltName", ()) or ():
        if kind != "DNS" or not value:
            continue
        name = str(value).lower().strip()
        if name not in names:
            names.append(name)
    return names



def tls_certificate(host: str, *, port: int = 443, timeout: float = 8.0) -> dict:
    """Read the TLS certificate of ``host`` ourselves (crt.sh equivalent).

    Returns a dict with ``valid`` (chain + hostname verified), ``issuer``,
    ``subject``, ``sans``, ``not_before``/``not_after``/``days_left``,
    ``sha256`` (of the DER certificate), ``protocol`` and ``error`` (empty on
    success).
    """
    host = (host or "").strip().lower()
    info: dict = {
        "host": host,
        "port": port,
        "valid": False,
        "issuer": "-",
        "subject": "-",
        "sans": [],
        "not_before": "-",
        "not_after": "-",
        "days_left": None,
        "sha256": "-",
        "protocol": "-",
        "error": "",
    }
    if not host:
        info["error"] = "no host"
        return info

    # 1) Validated handshake: gives the parsed certificate (incl. SAN list).
    try:
        context = ssl.create_default_context()
        with socket.create_connection((host, port), timeout=timeout) as raw:
            with context.wrap_socket(raw, server_hostname=host) as tls:
                der = tls.getpeercert(binary_form=True) or b""
                parsed = tls.getpeercert() or {}
                info["protocol"] = tls.version() or "-"
        issuer = _common_name(parsed.get("issuer"), "organizationName", "commonName")
        info["issuer"] = issuer or "-"
        info["subject"] = _common_name(
            parsed.get("subject"), "commonName", "organizationName"
        ) or "-"
        info["sans"] = _sans(parsed)[:SAN_LIMIT]
        info["not_before"], _ = _iso(parsed.get("notBefore", ""))
        info["not_after"], info["days_left"] = _iso(parsed.get("notAfter", ""))
        info["sha256"] = hashlib.sha256(der).hexdigest() if der else "-"
        info["valid"] = bool(der)
        return info
    except (ssl.SSLError, ssl.CertificateError, OSError) as exc:
        info["error"] = _short(exc)

    # 2) Unverified handshake: keeps the fingerprint + TLS version when the
    #    chain does not validate (expired / self-signed / hostname mismatch).
    try:
        context = ssl._create_unverified_context()  # noqa: SLF001 - stdlib helper
        with socket.create_connection((host, port), timeout=timeout) as raw:
            with context.wrap_socket(raw, server_hostname=host) as tls:
                der = tls.getpeercert(binary_form=True) or b""
                info["protocol"] = tls.version() or "-"
        info["sha256"] = hashlib.sha256(der).hexdigest() if der else "-"
    except OSError as exc:
        info["error"] = info["error"] or _short(exc)
    return info


def certificate_siblings(host: str, cert: dict, *, limit: int = 20) -> list[str]:
    """Registrable domains that share ``host``'s certificate (SAN list).

    Wildcards, infrastructure hosts (``is_denied_host``) and the seed itself are
    dropped: those prove nothing about the operator, only that a CDN is in use.
    """
    primary = registrable(host)
    out: list[str] = []
    for name in cert.get("sans", []) or []:
        name = str(name).lower().lstrip("*.").strip(".")
        if not name or "*" in name or is_denied_host(name):
            continue
        domain = registrable(name)
        if not domain or domain == primary or domain in out:
            continue
        out.append(domain)
    return out[:limit]


def _label(domain: str) -> str:
    first = registrable(domain).split(".")[0]
    return "".join(ch for ch in first if ch.isalnum())


def same_brand(left: str, right: str) -> bool:
    """True when two domains share a brand label (``muliabosdaftar`` ~ ``muliabos2``).

    A shared certificate alone is weak evidence (one Cloudflare certificate can
    cover hundreds of unrelated sites), so a certificate sibling is promoted to
    an operator domain only when the brand label is clearly the same.
    """
    a, b = _label(left), _label(right)
    if len(a) < 5 or len(b) < 5:
        return False
    return a in b or b in a


def _size(path: Path | str | None) -> str:
    if not path:
        return "-"
    try:
        size = float(Path(path).stat().st_size)
    except OSError:
        return "-"
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} GB"


def scan_record(
    *,
    final_url: str,
    title: str = "",
    status: int | str | None = None,
    ip: str = "",
    server: str = "",
    redirects: list[str] | None = None,
    tls: dict | None = None,
    har_path: Path | str | None = None,
    screenshot_path: Path | str | None = None,
) -> dict:
    """Build our own public scan record (urlscan.io equivalent).

    Every row comes from artefacts we keep in ``raw/``, so the jury can
    reproduce the record without trusting a third-party dashboard.
    """
    tls = tls or {}
    chain = " -> ".join(dict.fromkeys(redirects or [])) or "-"
    days = tls.get("days_left")
    return {
        "url_publik": final_url or "-",
        "judul": title or "-",
        "status_http": status if status is not None else "-",
        "ip": ip or "-",
        "server": server or "-",
        "rantai_redirect": chain,
        "tls_penerbit": tls.get("issuer") or "-",
        "tls_berlaku_sampai": (tls.get("not_after") or "-")
        + (f" ({days} hari)" if isinstance(days, int) else ""),
        "tls_sha256": tls.get("sha256") or "-",
        "tls_protokol": tls.get("protocol") or "-",
        "har": _size(har_path),
        "screenshot": _size(screenshot_path),
    }
