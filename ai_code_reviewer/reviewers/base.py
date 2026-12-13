"""The reviewer interface.

A reviewer takes the parsed diff plus the call graph of the changed tree and
returns findings. The offline rule engine and any hosted model implement the same
two methods, so swapping one for the other never changes the rest of the pipeline.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from ..callgraph import CallGraph
from ..diff import FileDiff

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
SEVERITIES = tuple(SEVERITY_ORDER)
CATEGORIES = ("bug", "security", "api", "performance", "maintainability", "testing")


@dataclass
class Finding:
    """One thing a reviewer wants a human to look at."""

    file: str
    line: int
    severity: str
    category: str
    rule: str
    message: str
    suggestion: str = ""
    in_diff: bool = True

    def __post_init__(self) -> None:
        if self.severity not in SEVERITY_ORDER:
            raise ValueError(f"unknown severity {self.severity!r}")
        if self.category not in CATEGORIES:
            raise ValueError(f"unknown category {self.category!r}")

    def to_dict(self) -> dict:
        return {
            "file": self.file,
            "line": self.line,
            "severity": self.severity,
            "category": self.category,
            "rule": self.rule,
            "message": self.message,
            "suggestion": self.suggestion,
            "in_diff": self.in_diff,
        }

    def sort_key(self):
        return (SEVERITY_ORDER[self.severity], self.file, self.line, self.rule)


@dataclass
class ReviewContext:
    """Everything a reviewer is allowed to look at."""

    diff: List[FileDiff]
    graph: CallGraph
    root: str
    sources: Dict[str, str] = field(default_factory=dict)

    def source_for(self, path: str) -> Optional[str]:
        return self.sources.get(path)

    @property
    def changed_files(self) -> List[str]:
        return [f.path for f in self.diff if f.status not in ("binary",)]


class Reviewer(ABC):
    """Base class: a name, and a review method."""

    name = "reviewer"

    @classmethod
    def available(cls) -> bool:
        """Whether this reviewer can run in the current environment."""
        return True

    @abstractmethod
    def review(self, context: ReviewContext) -> List[Finding]:
        """Return findings for this change, sorted by severity."""

    def __call__(self, context: ReviewContext) -> List[Finding]:
        return self.review(context)


def sort_findings(findings: List[Finding]) -> List[Finding]:
    return sorted(findings, key=lambda f: f.sort_key())
