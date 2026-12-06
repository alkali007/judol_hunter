"""Payment instrument extraction from the public page text.

Emits (each code at most once, aggregated):
  PAY_BANK, PAY_EWALLET, PAY_QRIS, PAY_VA, PAY_MAP.

Conservative: only claims a specific instrument when a concrete number/NMID
is actually present in the page text, so we never fabricate a finding (fake
claims are penalised by the jury).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..models import Evidence
from .context import CollectorContext
from .util import html_to_text, snippets, unique_html

BANKS: dict[str, str] = {
    "BCA": r"\bBCA\b|bank central asia",
    "BNI": r"\bBNI\b|bank negara indonesia",
    "BRI": r"\bBRI\b|bank rakyat indonesia",
    "Mandiri": r"\bmandiri\b",
    "BSI": r"\bBSI\b|bank syariah indonesia",
    "CIMB": r"\bcimb\b",
    "Permata": r"\bpermata\b",
    "Danamon": r"\bdanamon\b",
    "BTN": r"\bBTN\b",
    "OCBC": r"\bocbc\b",
    "Panin": r"\bpanin\b",
    "Mega": r"\bbank mega\b",
    "BJB": r"\bBJB\b",
    "Jago": r"\bbank jago\b",
    "SeaBank": r"\bseabank\b",
    "Blu": r"\bblu\b",
    "Sinarmas": r"\bsinarmas\b",
}

EWALLETS: dict[str, str] = {
    "DANA": r"\bdana\b",
    "OVO": r"\bovo\b",
    "GoPay": r"\bgopay\b",
    "ShopeePay": r"\bshopeepay\b",
    "LinkAja": r"\blinkaja\b",
    "Jenius": r"\bjenius\b",
    "Sakuku": r"\bsakuku\b",
}

GATEWAYS = (
    "midtrans", "xendit", "duitku", "tripay", "nicepay", "ipay88", "doku",
    "finpay", "faspay", "winpay", "paypro",
)

_METHOD_WORDS = (
    "bank transfer", "transfer bank", "local bank", "e-wallet", "ewallet",
    "pulsa", "qris", "virtual account", "deposit pulsa",
)

_NUM_RE = re.compile(r"(?<!\d)(\d[\d\s\-]{5,22}\d)(?!\d)")
_HOLDER_RE = re.compile(
    r"(?:a\.?\s*n\.?|atas\s*nama)\s*[:.]?\s*([A-Z][A-Z.\s]{2,40})",
    re.IGNORECASE,
)


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value)


def _near_number(text: str, start: int, end: int, radius: int = 80):
    low = max(0, start - radius)
    high = min(len(text), end + radius)
    for match in _NUM_RE.finditer(text[low:high]):
        digits = _digits(match.group(1))
        if 6 <= len(digits) <= 20:
            return digits
    return None


def _number_after(text: str, start: int, radius: int = 60):
    segment = text[start: start + radius]
    for match in _NUM_RE.finditer(segment):
        digits = _digits(match.group(1))
        if 6 <= len(digits) <= 20:
            return digits
    return None


_HOLDER_STOP = re.compile(
    r"\b(DANA|OVO|GOPAY|SHOPEEPAY|LINKAJA|SAKUKU|QRIS|NMID|VIRTUAL|ACCOUNT|VA|"
    r"BCA|BNI|BRI|MANDIRI|BSI|CIMB|PERMATA|DANAMON|BTN|OCBC|PANIN|MEGA|BJB|"
    r"JAGO|SEABANK|BLU|SINARMAS|DEPOSIT|MINIMAL|WHATSAPP|TELEGRAM|ONLINE)\b",
    re.IGNORECASE,
)


def _clean_holder(raw: str) -> str | None:
    name = _HOLDER_STOP.split(raw)[0]
    name = " ".join(name.split()[:4]).strip(" .,")
    return name or None


def _quote(text: str, start: int, end: int, pad: int = 30) -> str:
    return re.sub(
        r"\s+", " ", text[max(0, start - pad): min(len(text), end + pad)]
    ).strip()


@dataclass
class Payments:
    banks: list[dict] = field(default_factory=list)
    ewallets: list[dict] = field(default_factory=list)
    qris: list[dict] = field(default_factory=list)
    va: list[dict] = field(default_factory=list)
    gateways: list[str] = field(default_factory=list)
    methods: list[str] = field(default_factory=list)
    min_deposit: str | None = None
    max_deposit: str | None = None
    hours: str | None = None

    @property
    def has_instrument(self) -> bool:
        return bool(self.banks or self.ewallets or self.qris or self.va)


def extract(text: str) -> Payments:
    p = Payments()
    low = text.lower()

    for bank, pattern in BANKS.items():
        for match in re.finditer(pattern, text, re.IGNORECASE):
            number = _near_number(text, match.start(), match.end())
            if not number:
                continue
            holder = None
            hm = _HOLDER_RE.search(text, match.end(), min(len(text), match.end() + 160))
            if hm:
                holder = _clean_holder(hm.group(1))
            p.banks.append(
                {
                    "bank": bank,
                    "number": number,
                    "holder": holder,
                    "quote": _quote(text, match.start(), match.end()),
                }
            )
            break

    for wallet, pattern in EWALLETS.items():
        for match in re.finditer(pattern, text, re.IGNORECASE):
            number = _number_after(text, match.end())
            if not number:
                continue
            p.ewallets.append(
                {
                    "wallet": wallet,
                    "number": number,
                    "quote": _quote(text, match.start(), match.end()),
                }
            )
            break

    if "qris" in low:
        nmid = re.search(r"\bID[0-9A-Z]{10,}\b", text)
        merchant = re.search(
            r"(?:merchant|nama\s*toko)\s*[:\-]?\s*([A-Za-z0-9._-]{2,40})", text, re.I
        )
        if nmid or merchant:
            q = snippets(text, r"qris", 50, 1)
            p.qris.append(
                {
                    "nmid": nmid.group(0) if nmid else "-",
                    "merchant": merchant.group(1).strip() if merchant else "-",
                    "quote": q[0] if q else "",
                }
            )

    if re.search(r"\b(virtual account|va)\b", low):
        va = re.search(
            r"\b(?:virtual account|va)\b[^\d]{0,20}(\d{8,20})", text, re.IGNORECASE
        )
        if va:
            number = va.group(1)
            q = snippets(text, r"virtual account|\bva\b", 50, 1)
            p.va.append(
                {"prefix": number[:3], "number": number, "quote": q[0] if q else ""}
            )

    for gateway in GATEWAYS:
        if re.search(rf"\b{re.escape(gateway)}\b", low):
            p.gateways.append(gateway)

    for word in _METHOD_WORDS:
        if word in low:
            p.methods.append(word)

    md = re.search(
        r"(minimal|min\.?|minimum)\s*(deposit|dp)?\s*[:\-]?\s*(rp\.?\s*)?([\d.,]+)",
        text,
        re.IGNORECASE,
    )
    if md:
        p.min_deposit = re.sub(r"[.,]+$", "", md.group(4))
    xd = re.search(
        r"(maksimal|max\.?)\s*(deposit|dp)?\s*[:\-]?\s*(rp\.?\s*)?([\d.,]+)",
        text,
        re.IGNORECASE,
    )
    if xd:
        p.max_deposit = re.sub(r"[.,]+$", "", xd.group(4))
    hr = re.search(r"(24\s*jam|jam\s*operasional[^\n]{0,40}|online\s*24\s*jam)", low)
    if hr:
        p.hours = re.sub(r"\s+", " ", hr.group(0))

    return p


def collect(ctx: CollectorContext) -> list[Evidence]:
    html = "\n".join(unique_html(ctx.pages.pages)) if ctx.pages else ""
    text = html_to_text(html)
    if not text:
        return []

    p = extract(text)
    evidence: list[Evidence] = []

    if p.banks:
        rows = "; ".join(
            f"{b['bank']} {b['number']}"
            + (f" a.n. {b['holder']}" if b["holder"] else "")
            for b in p.banks
        )
        evidence.append(
            Evidence(
                item_code="PAY_BANK",
                page_key="payment",
                summary=f"{len(p.banks)} rekening bank terpampang",
                data={"rekening": rows, "kutipan": p.banks[0]["quote"]},
            )
        )
    if p.ewallets:
        rows = "; ".join(f"{e['wallet']} {e['number']}" for e in p.ewallets)
        evidence.append(
            Evidence(
                item_code="PAY_EWALLET",
                page_key="payment",
                summary=f"{len(p.ewallets)} e-wallet terpampang",
                data={"e_wallet": rows, "kutipan": p.ewallets[0]["quote"]},
            )
        )
    if p.qris:
        q = p.qris[0]
        evidence.append(
            Evidence(
                item_code="PAY_QRIS",
                page_key="payment",
                summary="QRIS / NMID terpampang",
                data={"nmid": q["nmid"], "merchant": q["merchant"], "kutipan": q["quote"]},
            )
        )
    if p.va:
        v = p.va[0]
        evidence.append(
            Evidence(
                item_code="PAY_VA",
                page_key="payment",
                summary="Virtual Account terpampang",
                data={"prefix": v["prefix"], "va": v["number"], "kutipan": v["quote"]},
            )
        )

    if p.has_instrument and (p.min_deposit or p.hours or p.gateways):
        evidence.append(
            Evidence(
                item_code="PAY_MAP",
                page_key="payment",
                summary="Peta pembayaran (instrumen, gateway, minimum, jam)",
                data={
                    "instrumen": ", ".join(
                        [b["bank"] for b in p.banks]
                        + [e["wallet"] for e in p.ewallets]
                    )
                    or ", ".join(p.methods)
                    or "-",
                    "payment_gateway": ", ".join(p.gateways) or "-",
                    "min_deposit": p.min_deposit or "-",
                    "max_deposit": p.max_deposit or "-",
                    "jam": p.hours or "-",
                },
            )
        )

    return evidence
