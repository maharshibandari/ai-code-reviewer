import difflib
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ai_code_reviewer.callgraph import CallGraph
from ai_code_reviewer.diff import parse_diff
from ai_code_reviewer.reviewers import get_reviewer
from ai_code_reviewer.reviewers.base import ReviewContext


def make_diff(before: dict, after: dict) -> str:
    """Build a git-style unified diff between two {path: text} trees."""
    out = []
    for path in sorted(set(before) | set(after)):
        old, new = before.get(path, ""), after.get(path, "")
        if old == new:
            continue
        if path not in before:
            out.append(f"diff --git a/{path} b/{path}\nnew file mode 100644\n")
        elif path not in after:
            out.append(f"diff --git a/{path} b/{path}\ndeleted file mode 100644\n")
        else:
            out.append(f"diff --git a/{path} b/{path}\n")
        out.extend(difflib.unified_diff(old.splitlines(keepends=True),
                                        new.splitlines(keepends=True),
                                        fromfile=f"a/{path}", tofile=f"b/{path}", n=3))
    return "".join(out)


def write_tree(root, files: dict) -> None:
    for path, text in files.items():
        full = root / path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(text, encoding="utf-8")


def review(before: dict, after: dict, root):
    write_tree(root, after)
    context = ReviewContext(diff=parse_diff(make_diff(before, after)),
                            graph=CallGraph.build(str(root)), root=str(root),
                            sources=dict(after))
    return get_reviewer("offline").review(context)


@pytest.fixture
def reviewer(tmp_path):
    def run(before: dict, after: dict):
        return review(before, after, tmp_path)
    return run
