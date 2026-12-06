"""Shared context passed to every collector."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..config import Settings
from ..crawl.crawler import CrawlResult


@dataclass
class CollectorContext:
    seed: str
    pages: CrawlResult
    settings: Settings
    workspace: Any = None  # store.Workspace
    netra: Any = None  # netra.NetraClient
    browser: Any = None  # crawl.browser.BrowserResult (captured main page)
    cluster_claim: list[str] = field(default_factory=list)
    #: TLS certificate of the primary host (discovery.infra.tls_certificate).
    tls: dict = field(default_factory=dict)
    #: Provenance of what really ran, so ``tools_used`` never lists a tool that
    #: was not used (an unverifiable claim costs points at audit).
    sources: list[str] = field(default_factory=list)

    def add_source(self, label: str) -> None:
        """Record a tool/technique that actually ran (deduplicated, in order)."""
        label = (label or "").strip()
        if label and label not in self.sources:
            self.sources.append(label)

