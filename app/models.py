"""Pydantic models mirroring the submission contract in ``CONTEXT.md``."""

from __future__ import annotations

import re
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

_SEED_RE = re.compile(
    r"^(?=.{1,253}$)"
    r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"[a-z]{2,63}$"
)


class CategoryClaim(str, Enum):
    judol = "judol"
    penipuan = "penipuan"
    ilegal_lain = "ilegal_lain"
    tidak_yakin = "tidak_yakin"


class ClaimItem(BaseModel):
    """A single entry in the ``claims`` array."""

    model_config = ConfigDict(extra="forbid")

    item_code: str
    evidence_page: int = Field(ge=1, description="Physical PDF page, 1-based")
    ref_id: str | None = None


class Submission(BaseModel):
    """The full ``claims.json`` document."""

    model_config = ConfigDict(extra="allow")

    submission_id: str | None = None
    team: str | None = None
    seed_domain: str
    category_claim: CategoryClaim
    found_at: datetime
    claims: list[ClaimItem]
    cluster_claim: list[str] = Field(default_factory=list)
    tools_used: list[str] = Field(default_factory=list)
    ai_used: list[str] = Field(default_factory=list)
    contact: str | None = None

    @field_validator("seed_domain")
    @classmethod
    def _normalize_seed(cls, value: str) -> str:
        seed = value.strip().lower().rstrip(".")
        if seed.startswith("www."):
            seed = seed[4:]
        if "://" in seed or "/" in seed or ":" in seed:
            raise ValueError(
                "seed_domain must be a bare domain "
                "(no scheme, path, or port) — e.g. 'abc-slot123.xyz'"
            )
        if not _SEED_RE.match(seed):
            raise ValueError(f"invalid seed_domain: {value!r}")
        return seed

    @field_validator("found_at")
    @classmethod
    def _require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError(
                "found_at must include a timezone offset, e.g. "
                "'2026-12-05T14:20:00+07:00'"
            )
        return value


class Evidence(BaseModel):
    """A collected fact that supports one claim (internal, pre-dossier)."""

    model_config = ConfigDict(extra="allow")

    item_code: str
    summary: str = ""
    page_key: str = "misc"
    data: dict[str, Any] = Field(default_factory=dict)
