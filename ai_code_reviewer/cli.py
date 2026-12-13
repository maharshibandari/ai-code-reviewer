"""Command line entry points.

    python -m ai_code_reviewer review --diff change.diff --repo . --out report
    python -m ai_code_reviewer benchmark --corpus benchmarks/cases
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

from .callgraph import CallGraph
from .diff import parse_diff
from .report import build_report, to_markdown, write_reports
from .reviewers import get_reviewer
from .reviewers.base import SEVERITY_ORDER, ReviewContext


def _read_diff(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _load_sources(root: str, paths: List[str]) -> dict:
    sources = {}
    for path in paths:
        full = os.path.join(root, path)
        if os.path.isfile(full):
            try:
                with open(full, "r", encoding="utf-8") as fh:
                    sources[path] = fh.read()
            except (OSError, UnicodeDecodeError):
                continue
    return sources


def build_context(diff_text: str, root: str) -> ReviewContext:
    """Parse the diff, index the tree, and collect what the reviewers may read."""
    files = parse_diff(diff_text)
    sources = _load_sources(root, [f.path for f in files])
    graph = CallGraph.build(root)
    return ReviewContext(diff=files, graph=graph, root=root, sources=sources)


def cmd_review(args: argparse.Namespace) -> int:
    context = build_context(_read_diff(args.diff), args.repo)
    if not context.diff:
        print("no file changes found in the diff", file=sys.stderr)
        return 2

    reviewer = get_reviewer(args.reviewer, model=args.model) if args.model else \
        get_reviewer(args.reviewer)
    findings = reviewer.review(context)

    if args.min_severity:
        cutoff = SEVERITY_ORDER[args.min_severity]
        findings = [f for f in findings if SEVERITY_ORDER[f.severity] <= cutoff]

    changed_functions = []
    for file_diff in context.diff:
        if file_diff.path not in context.sources:
            continue
        changed_functions.extend(
            context.graph.functions_touching(file_diff.path, file_diff.added_line_numbers())
        )
    changed_functions = sorted({f.qualname: f for f in changed_functions}.values(),
                               key=lambda f: (f.file, f.lineno))

    report = build_report(context.diff, findings, context.graph, reviewer.name,
                          changed_functions, source_label=args.diff)

    if args.out:
        written = write_reports(report, args.out, args.format)
        for path in written:
            print(f"wrote {path}")
    else:
        sys.stdout.write(to_markdown(report))

    if args.fail_on:
        cutoff = SEVERITY_ORDER[args.fail_on]
        if any(SEVERITY_ORDER[f.severity] <= cutoff for f in findings):
            print(f"findings at or above {args.fail_on}", file=sys.stderr)
            return 1
    return 0


def cmd_benchmark(args: argparse.Namespace) -> int:
    from .benchmark import evaluate_corpus, render_markdown, render_json

    results = evaluate_corpus(args.corpus, reviewer_name=args.reviewer)
    if args.format == "json":
        text = render_json(results)
    else:
        text = render_markdown(results)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(text)
    return 0 if results.total_expected else 2


def cmd_graph(args: argparse.Namespace) -> int:
    graph = CallGraph.build(args.repo)
    rows = []
    for qualname in sorted(graph.functions):
        info = graph.functions[qualname]
        rows.append({
            "function": qualname,
            "file": info.file,
            "line": info.lineno,
            "signature": info.signature,
            "callers": [f"{s.caller}:{s.lineno}" for s in graph.callers_of(qualname)],
        })
    import json

    print(json.dumps({"functions": rows, "parse_errors": graph.parse_errors}, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai_code_reviewer",
        description="Review a git diff: parse it, map its blast radius, then flag problems.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    review = sub.add_parser("review", help="review one diff")
    review.add_argument("--diff", required=True, help="path to a unified diff, or - for stdin")
    review.add_argument("--repo", default=".", help="root of the tree the diff applies to")
    review.add_argument("--reviewer", default="offline", help="offline (default) or openai")
    review.add_argument("--model", default=None, help="model name for the openai reviewer")
    review.add_argument("--out", default=None,
                        help="write <out>.md and/or <out>.json instead of printing")
    review.add_argument("--format", default="both", choices=["both", "json", "markdown"])
    review.add_argument("--min-severity", default=None, choices=list(SEVERITY_ORDER))
    review.add_argument("--fail-on", default=None, choices=list(SEVERITY_ORDER),
                        help="exit 1 if any finding is at or above this severity")
    review.set_defaults(func=cmd_review)

    bench = sub.add_parser("benchmark", help="score the reviewer against labelled cases")
    bench.add_argument("--corpus", default="benchmarks/cases")
    bench.add_argument("--reviewer", default="offline")
    bench.add_argument("--format", default="markdown", choices=["markdown", "json"])
    bench.add_argument("--out", default=None)
    bench.set_defaults(func=cmd_benchmark)

    graph = sub.add_parser("graph", help="dump the call graph of a tree as JSON")
    graph.add_argument("--repo", default=".")
    graph.set_defaults(func=cmd_graph)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
