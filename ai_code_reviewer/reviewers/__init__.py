"""Reviewer implementations. `get_reviewer` is the only thing the CLI needs."""

from __future__ import annotations

from .base import CATEGORIES, SEVERITIES, SEVERITY_ORDER, Finding, ReviewContext, Reviewer
from .offline import OfflineReviewer

__all__ = [
    "CATEGORIES",
    "SEVERITIES",
    "SEVERITY_ORDER",
    "Finding",
    "OfflineReviewer",
    "ReviewContext",
    "Reviewer",
    "get_reviewer",
]


def get_reviewer(name: str = "offline", **kwargs) -> Reviewer:
    """Build a reviewer by name. `offline` needs nothing; others may need a key."""
    if name in ("offline", "offline-rules", "rules"):
        return OfflineReviewer()
    if name in ("openai", "openai-compatible", "llm"):
        from .openai_compatible import OpenAICompatibleReviewer

        return OpenAICompatibleReviewer(**kwargs)
    raise ValueError(f"unknown reviewer {name!r} (try: offline, openai)")
