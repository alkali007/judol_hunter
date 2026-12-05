"""Per-seed workspace: where raw evidence and outputs live.

Layout::

    submissions/<seed_domain>/
        raw/              # fetched HTML/headers/screenshots (git-ignored)
        evidence.json     # structured findings
        claims.json       # submission
        dossier.pdf       # dossier
        ai_usage.jsonl    # every Netra call, for ai_used + "Metode"
"""

from __future__ import annotations

import json
from pathlib import Path

from .models import Evidence, Submission


class Workspace:
    def __init__(self, seed: str, root: Path | str = "submissions") -> None:
        self.seed = seed
        self.base = Path(root) / seed
        self.raw = self.base / "raw"

    def ensure(self) -> "Workspace":
        self.raw.mkdir(parents=True, exist_ok=True)
        return self

    # paths
    @property
    def claims_path(self) -> Path:
        return self.base / "claims.json"

    @property
    def dossier_path(self) -> Path:
        return self.base / "dossier.pdf"

    @property
    def evidence_path(self) -> Path:
        return self.base / "evidence.json"

    @property
    def ai_usage_path(self) -> Path:
        return self.base / "ai_usage.jsonl"

    # claims
    def load_claims(self) -> Submission:
        return Submission.model_validate_json(
            self.claims_path.read_text(encoding="utf-8")
        )

    def save_claims(self, submission: Submission) -> None:
        self.base.mkdir(parents=True, exist_ok=True)
        self.claims_path.write_text(
            submission.model_dump_json(indent=2, exclude_none=True),
            encoding="utf-8",
        )

    # evidence
    def load_evidence(self) -> list[Evidence]:
        if not self.evidence_path.exists():
            return []
        raw = json.loads(self.evidence_path.read_text(encoding="utf-8"))
        return [Evidence.model_validate(item) for item in raw]

    def save_evidence(self, evidence: list[Evidence]) -> None:
        self.base.mkdir(parents=True, exist_ok=True)
        payload = [e.model_dump() for e in evidence]
        self.evidence_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    # AI usage log
    def append_ai_usage(self, record: dict) -> None:
        self.base.mkdir(parents=True, exist_ok=True)
        with self.ai_usage_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def save_raw(self, name: str, content: str | bytes) -> Path:
        self.raw.mkdir(parents=True, exist_ok=True)
        path = self.raw / name
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8", errors="replace")
        return path
