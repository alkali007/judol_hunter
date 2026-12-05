"""Runtime settings, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# Repository root = the parent of the ``app`` package.
REPO_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    netra_api_key: str | None
    netra_base_url: str
    netra_model: str
    netra_rpm: int
    submissions_dir: Path

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            netra_api_key=os.getenv("NETRA_API_KEY") or None,
            netra_base_url=os.getenv(
                "NETRA_BASE_URL", "https://api.netraruntime.com/v1"
            ).rstrip("/"),
            netra_model=os.getenv(
                "NETRA_MODEL", "deepseek/deepseek-v4.1-flash:uncensored"
            ),
            netra_rpm=int(os.getenv("NETRA_RPM", "30")),
            submissions_dir=Path(
                os.getenv("SUBMISSIONS_DIR", str(REPO_ROOT / "submissions"))
            ),
        )
