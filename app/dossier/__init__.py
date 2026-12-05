"""Dossier PDF assembly (text layer required)."""

from .builder import DossierPage, build_pdf
from .page_map import PageAssignment, assign

__all__ = ["DossierPage", "build_pdf", "PageAssignment", "assign"]
