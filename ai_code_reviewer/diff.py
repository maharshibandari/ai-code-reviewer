"""Parse a unified diff into data a program can reason about.

The output is deliberately boring: files, hunks and lines, each carrying both the
old and the new line number. Everything downstream (the call graph, the rules, the
report) needs those numbers, because a finding is useless without the line a reader
should look at in the new file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterator, List, Optional, Tuple

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$")
_GIT_HEADER_RE = re.compile(r"^diff --git a/(.*) b/(.*)$")

CONTEXT, ADDED, REMOVED = "context", "added", "removed"


@dataclass
class Line:
    """One line inside a hunk."""

    kind: str                      # "context", "added" or "removed"
    text: str                      # the line itself, without the +/-/space marker
    old_lineno: Optional[int] = None
    new_lineno: Optional[int] = None


@dataclass
class Hunk:
    old_start: int
    old_len: int
    new_start: int
    new_len: int
    section: str = ""
    lines: List[Line] = field(default_factory=list)

    @property
    def header(self) -> str:
        return (f"@@ -{self.old_start},{self.old_len} "
                f"+{self.new_start},{self.new_len} @@{(' ' + self.section) if self.section else ''}")

    @property
    def added(self) -> List[Line]:
        return [ln for ln in self.lines if ln.kind == ADDED]

    @property
    def removed(self) -> List[Line]:
        return [ln for ln in self.lines if ln.kind == REMOVED]


@dataclass
class FileDiff:
    """One file's worth of change."""

    old_path: Optional[str] = None
    new_path: Optional[str] = None
    status: str = "modified"        # modified | added | deleted | renamed | binary
    hunks: List[Hunk] = field(default_factory=list)

    @property
    def path(self) -> str:
        """The path in the new tree, falling back to the old path for deletions."""
        return self.new_path or self.old_path or ""

    @property
    def is_test(self) -> bool:
        p = self.path
        name = p.rsplit("/", 1)[-1]
        return ("/tests/" in f"/{p}" or p.startswith("tests/")
                or name.startswith("test_") or name.endswith("_test.py"))

    def added_lines(self) -> Iterator[Tuple[int, str]]:
        for hunk in self.hunks:
            for ln in hunk.added:
                yield ln.new_lineno, ln.text

    def removed_lines(self) -> Iterator[Tuple[int, str]]:
        for hunk in self.hunks:
            for ln in hunk.removed:
                yield ln.old_lineno, ln.text

    def added_line_numbers(self) -> set:
        return {n for n, _ in self.added_lines()}

    def changed_line_numbers(self) -> set:
        return {n for n, _ in self.added_lines()}

    def stats(self) -> Tuple[int, int]:
        additions = sum(1 for _ in self.added_lines())
        deletions = sum(1 for _ in self.removed_lines())
        return additions, deletions


def _clean_path(raw: str) -> Optional[str]:
    path = raw.split("\t")[0].strip()
    if path == "/dev/null":
        return None
    for prefix in ("a/", "b/"):
        if path.startswith(prefix):
            return path[len(prefix):]
    return path


def parse_diff(text: str) -> List[FileDiff]:
    """Parse a unified diff (`git diff` or `diff -u` output) into FileDiffs."""
    files: List[FileDiff] = []
    current: Optional[FileDiff] = None
    hunk: Optional[Hunk] = None
    remaining_old = remaining_new = 0
    old_no = new_no = 0

    for raw in text.splitlines():
        # Inside a hunk we count lines instead of trusting prefixes, because a
        # removed line may itself start with "--" and look like a file header.
        if hunk is not None and (remaining_old > 0 or remaining_new > 0):
            if raw.startswith("\\"):          # "\ No newline at end of file"
                continue
            if raw.startswith("+"):
                hunk.lines.append(Line(ADDED, raw[1:], None, new_no))
                new_no += 1
                remaining_new -= 1
                continue
            if raw.startswith("-"):
                hunk.lines.append(Line(REMOVED, raw[1:], old_no, None))
                old_no += 1
                remaining_old -= 1
                continue
            body = raw[1:] if raw.startswith(" ") else raw
            hunk.lines.append(Line(CONTEXT, body, old_no, new_no))
            old_no += 1
            new_no += 1
            remaining_old -= 1
            remaining_new -= 1
            continue

        if raw.startswith("diff --git "):
            current = FileDiff()
            files.append(current)
            hunk = None
            match = _GIT_HEADER_RE.match(raw)
            if match:
                current.old_path, current.new_path = match.group(1), match.group(2)
            continue
        if raw.startswith("--- "):
            if current is None:
                current = FileDiff()
                files.append(current)
            path = _clean_path(raw[4:])
            if path is None:
                current.status = "added"
                current.old_path = None
            else:
                current.old_path = path
            continue
        if raw.startswith("+++ "):
            if current is None:
                current = FileDiff()
                files.append(current)
            path = _clean_path(raw[4:])
            if path is None:
                current.status = "deleted"
                current.new_path = None
            else:
                current.new_path = path
            continue
        if current is None:
            continue
        if raw.startswith("new file mode"):
            current.status = "added"
            continue
        if raw.startswith("deleted file mode"):
            current.status = "deleted"
            continue
        if raw.startswith("rename from "):
            current.status = "renamed"
            current.old_path = raw[len("rename from "):].strip()
            continue
        if raw.startswith("rename to "):
            current.status = "renamed"
            current.new_path = raw[len("rename to "):].strip()
            continue
        if raw.startswith("Binary files ") or raw.startswith("GIT binary patch"):
            current.status = "binary"
            continue
        match = _HUNK_RE.match(raw)
        if match:
            old_start = int(match.group(1))
            old_len = int(match.group(2)) if match.group(2) is not None else 1
            new_start = int(match.group(3))
            new_len = int(match.group(4)) if match.group(4) is not None else 1
            hunk = Hunk(old_start, old_len, new_start, new_len, match.group(5).strip())
            current.hunks.append(hunk)
            remaining_old, remaining_new = old_len, new_len
            old_no, new_no = old_start, new_start
            continue

    # Drop sections that carry no path at all (stray headers in hand-written diffs).
    return [f for f in files if f.old_path or f.new_path]
