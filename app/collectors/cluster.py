"""Cluster / operator expansion signals.

Emits: KLASTER_SIG1, KLASTER_SIG2, KLASTER_3, KLASTER_10.

Conservative: builds operator domains from the redirect chain + harvested
candidates, groups signals into classes, and only claims multi-domain items
when the distinct-operator count actually supports it.
"""

from __future__ import annotations

from urllib.parse import urlparse

from ..crawl.harvest import registrable
from ..discovery.infra import certificate_siblings, same_brand
from ..models import Evidence
from .context import CollectorContext
from .util import unique_html


def collect(ctx: CollectorContext) -> list[Evidence]:
    from ..crawl.harvest import harvest_domains, is_denied_host

    browser = ctx.browser
    html = "\n".join(unique_html(ctx.pages.pages)) if ctx.pages else ""
    base = getattr(browser, "final_url", None) or f"https://{ctx.seed}/"
    primary = getattr(browser, "final_host", None) or ctx.seed
    title = getattr(browser, "title", "") or ""
    har_path = getattr(browser, "har_path", None)

    harvested = harvest_domains(
        html, base_url=base, title=title, primary_host=primary, har_path=har_path
    )

    op_regs: set[str] = set()
    for cand in harvested.candidates:
        if cand.role == "operator":
            op_regs.add(cand.registrable)

    redirect_hosts: list[str] = []
    for hop in getattr(browser, "redirects", []) or []:
        host = urlparse(hop).hostname
        if host and not is_denied_host(host):
            redirect_hosts.append(host.lower())
            op_regs.add(registrable(host))

    primary_reg = registrable(primary) if primary else ""
    op_regs.discard(primary_reg)
    op_regs = {d for d in op_regs if d}

    # Certificate siblings (our own crt.sh replacement — see discovery.infra).
    # A certificate shared with a same-brand domain is operator evidence; an
    # unrelated SAN is a weak signal only (CDN certificates cover many sites),
    # so it stays out of cluster_claim.
    cert_hosts = certificate_siblings(primary, getattr(ctx, "tls", {}) or {})
    brand_hosts = {d for d in cert_hosts if same_brand(primary, d)}
    op_regs |= brand_hosts

    asset_regs = {c.registrable for c in harvested.candidates if c.role == "asset"}
    pay_regs = {c.registrable for c in harvested.candidates if c.role == "payment"}

    ctx.cluster_claim = sorted(op_regs)

    signals: dict[str, str] = {}
    if len({registrable(h) for h in redirect_hosts} - {primary_reg}) >= 1:
        signals["redirect"] = "rantai redirect: " + " -> ".join(
            dict.fromkeys(redirect_hosts)
        )
    if asset_regs:
        signals["asset"] = "host aset bersama: " + ", ".join(sorted(asset_regs))
    if pay_regs:
        signals["payment"] = "host pembayaran bersama: " + ", ".join(sorted(pay_regs))
    if cert_hosts:
        signals["sertifikat"] = (
            "sertifikat TLS yang sama memuat: " + ", ".join(cert_hosts[:8])
        )

    evidence: list[Evidence] = []
    domains_text = ", ".join(sorted(op_regs)) or "-"

    if signals:
        evidence.append(
            Evidence(
                item_code="KLASTER_SIG1",
                page_key="cluster",
                summary="Satu sinyal klaster terdeteksi",
                data={"sinyal": next(iter(signals.values())), "domain_operator": domains_text},
            )
        )
    if len(signals) >= 2:
        evidence.append(
            Evidence(
                item_code="KLASTER_SIG2",
                page_key="cluster",
                summary=f"{len(signals)} kelas sinyal klaster independen",
                data={
                    "kelas_sinyal": ", ".join(sorted(signals)),
                    "rincian": " | ".join(signals.values()),
                    "domain_operator": domains_text,
                },
            )
        )
    if len(op_regs) >= 3:
        evidence.append(
            Evidence(
                item_code="KLASTER_3",
                page_key="cluster",
                summary=f"{len(op_regs)} domain operator terverifikasi",
                data={"domain": ", ".join(sorted(op_regs))},
            )
        )
    if len(op_regs) >= 10:
        evidence.append(
            Evidence(
                item_code="KLASTER_10",
                page_key="cluster",
                summary=f"{len(op_regs)} domain operator terverifikasi (>=10)",
                data={"domain": ", ".join(sorted(op_regs))},
            )
        )

    return evidence
