"""HTTP / DNS / TLS / WHOIS fingerprinting.

Emits: EVID_BASIC, EVID_ACTIVE, EVID_FINGERPRINT.

Data to capture (public only):
  * ``curl -sSI`` headers, final status, redirect chain
  * ``dig A`` / ``dig NS`` -> IP, nameservers
  * TLS certificate SAN / issuer
  * WHOIS registrar, creation date
  * IP -> ASN / hosting
"""

from __future__ import annotations

from ..models import Evidence
from .context import CollectorContext


def collect(ctx: CollectorContext) -> list[Evidence]:
    raise NotImplementedError("probe.collect not implemented yet")
