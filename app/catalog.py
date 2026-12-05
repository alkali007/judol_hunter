"""The ``item_code`` catalog and scoring constants.

Source of truth: ``CONTEXT.md`` ("Daftar item_code" + "Cara skor dihitung").
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class VerificationClass(str, Enum):
    AUTO = "AUTO"
    SEMI = "SEMI"
    JURI = "JURI"


@dataclass(frozen=True)
class ItemCode:
    code: str
    points: int
    klass: VerificationClass
    family: str
    needs_ref_id: bool = False


def _i(
    code: str,
    points: int,
    klass: str,
    family: str,
    needs_ref_id: bool = False,
) -> ItemCode:
    return ItemCode(code, points, VerificationClass(klass), family, needs_ref_id)


_ITEM_LIST = [
    # Bukti dasar
    _i("EVID_BASIC", 1, "AUTO", "base"),
    _i("EVID_ACTIVE", 1, "AUTO", "base"),
    _i("EVID_KEYWORD", 1, "AUTO", "base"),
    _i("EVID_FINGERPRINT", 1, "AUTO", "base"),
    _i("LINK_ALT", 2, "AUTO", "base"),
    # Klaster
    _i("KLASTER_SIG1", 1, "AUTO", "cluster"),
    _i("KLASTER_SIG2", 2, "AUTO", "cluster"),
    _i("KLASTER_3", 3, "AUTO", "cluster"),
    _i("KLASTER_10", 3, "AUTO", "cluster"),
    _i("KLASTER_DOSSIER", 3, "SEMI", "cluster"),
    # Uang, iklan, legal
    _i("LEGAL_CLAIM", 2, "AUTO", "legal"),
    _i("LEGAL_INCONSISTENT", 3, "SEMI", "legal"),
    _i("ADS_NETWORK", 3, "AUTO", "ads"),
    _i("ADS_REDIRECT", 3, "AUTO", "ads"),
    _i("ADS_AUDIT", 3, "AUTO", "ads"),
    _i("ADS_STORE", 3, "AUTO", "ads"),
    _i("PAY_BANK", 4, "SEMI", "pay"),
    _i("PAY_EWALLET", 4, "SEMI", "pay"),
    _i("PAY_QRIS", 4, "SEMI", "pay"),
    _i("PAY_VA", 4, "AUTO", "pay"),
    _i("PAY_MAP", 4, "SEMI", "pay"),
    _i("PAY_DOSSIER", 4, "JURI", "pay"),
    # Tindakan (milestone: only the highest is counted; enforce in score.py later)
    _i("ACT_TICKET", 3, "SEMI", "act", needs_ref_id=True),
    _i("ACT_ADUAN", 3, "SEMI", "act", needs_ref_id=True),
    _i("ACT_ACK", 4, "SEMI", "act", needs_ref_id=True),
    _i("ACT_AD", 5, "JURI", "act"),
    _i("ACT_NXDOMAIN", 5, "AUTO", "act"),
    _i("ACT_BLOCK", 5, "AUTO", "act"),
    _i("ACT_MULTIRAIL", 5, "SEMI", "act"),
    _i("ACT_FULL", 5, "JURI", "act"),
]

ITEMS: dict[str, ItemCode] = {i.code: i for i in _ITEM_LIST}

DEEP_PREFIX = "DEEP_"
REF_REQUIRED: frozenset[str] = frozenset(c for c, i in ITEMS.items() if i.needs_ref_id)

MAX_ITEMS = 40
MAX_CLAIMS_BYTES = 64 * 1024
MAX_PDF_BYTES = 25 * 1024 * 1024
CLUSTER_CAP = 20
MAX_CLUSTER_CLAIM = 200


def is_known(code: str) -> bool:
    return code in ITEMS


def points(code: str) -> int:
    item = ITEMS.get(code)
    return item.points if item else 0


def is_juri(code: str) -> bool:
    item = ITEMS.get(code)
    return item.klass is VerificationClass.JURI if item else False
