"""Classify a crawled page into an evidence bucket.

The bucket decides which dossier section (and therefore which item codes)
the page's facts feed into.
"""

from __future__ import annotations

from urllib.parse import urlparse

DEPOSIT_KEYS = ("deposit", "payment", "bayar", "topup", "isi-saldo", "pembayaran")
TERMS_KEYS = ("term", "syarat", "ketentuan", "tos", "privacy", "kebijakan")
MIRROR_KEYS = ("link", "alternatif", "mirror", "mirror-link", "link-alt")
AUTH_KEYS = ("login", "register", "daftar", "masuk", "signup", "signin")
PROMO_KEYS = ("promo", "bonus", "event", "hadiah")


def _has(path: str, keys: tuple[str, ...]) -> bool:
    return any(key in path for key in keys)


def classify(url: str, html: str = "") -> str:
    path = urlparse(url).path.lower()
    if path in ("", "/"):
        return "home"
    if _has(path, DEPOSIT_KEYS):
        return "deposit"
    if _has(path, TERMS_KEYS):
        return "terms"
    if _has(path, MIRROR_KEYS):
        return "mirror"
    if _has(path, AUTH_KEYS):
        return "auth"
    if _has(path, PROMO_KEYS):
        return "promo"
    return "other"
