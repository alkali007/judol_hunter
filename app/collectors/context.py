"""Shared context passed to every collector."""

from __future__ import annotations

from dataclasses import dataclass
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
