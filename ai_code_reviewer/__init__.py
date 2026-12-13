"""ai-code-reviewer: parse a diff, map its blast radius, then review it."""

from .callgraph import CallGraph
from .diff import parse_diff
from .report import build_report, to_json, to_markdown
from .reviewers import Finding, OfflineReviewer, ReviewContext, Reviewer, get_reviewer

__all__ = [
    "CallGraph",
    "Finding",
    "OfflineReviewer",
    "ReviewContext",
    "Reviewer",
    "build_report",
    "get_reviewer",
    "parse_diff",
    "to_json",
    "to_markdown",
]
__version__ = "1.0.0"
