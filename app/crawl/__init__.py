"""Public-page discovery: crawling + (later) network/HAR interception."""

from .browser import BrowserResult, capture as capture_browser
from .crawler import CrawlResult, Page, capture_har, crawl
from .page_classify import classify

__all__ = [
    "CrawlResult",
    "Page",
    "crawl",
    "capture_har",
    "BrowserResult",
    "capture_browser",
    "classify",
]
