"""Render findings as a JSON object and as Markdown a human can read in a PR."""

from __future__ import annotations

import json
from typing import Dict, List

from .callgraph import CallGraph, FunctionInfo
from .diff import FileDiff
from .reviewers.base import SEVERITY_ORDER, Finding

SEVERITY_BADGE = {
    "critical": "**critical**",
    "high": "**high**",
    "medium": "medium",
    "low": "low",
    "info": "info",
}


def _summary(findings: List[Finding]) -> dict:
    by_severity: Dict[str, int] = {s: 0 for s in SEVERITY_ORDER}
    by_category: Dict[str, int] = {}
    by_file: Dict[str, int] = {}
    for f in findings:
        by_severity[f.severity] = by_severity.get(f.severity, 0) + 1
        by_category[f.category] = by_category.get(f.category, 0) + 1
        by_file[f.file] = by_file.get(f.file, 0) + 1
    return {
        "total": len(findings),
        "by_severity": {k: v for k, v in by_severity.items() if v},
        "by_category": dict(sorted(by_category.items())),
        "by_file": dict(sorted(by_file.items())),
    }


def build_report(diff_files: List[FileDiff], findings: List[Finding],
                 graph: CallGraph, reviewer_name: str, changed_functions: List[FunctionInfo],
                 source_label: str = "") -> dict:
    """The structured report: what changed, what was flagged, what depends on it."""
    additions = sum(f.stats()[0] for f in diff_files)
    deletions = sum(f.stats()[1] for f in diff_files)
    blast = {}
    for func in changed_functions:
        callers = graph.callers_of(func.qualname)
        if not callers:
            continue
        blast[func.qualname] = sorted(
            {"%s:%d (%s)" % (graph.functions[s.caller].file if s.caller in graph.functions else "?",
                             s.lineno, s.caller or "<module>") for s in callers}
        )
    return {
        "meta": {
            "reviewer": reviewer_name,
            "diff": source_label,
            "files_changed": len([f for f in diff_files if f.status != "binary"]),
            "additions": additions,
            "deletions": deletions,
            "files": [
                {"path": f.path, "status": f.status,
                 "additions": f.stats()[0], "deletions": f.stats()[1]}
                for f in diff_files
            ],
        },
        "summary": _summary(findings),
        "findings": [f.to_dict() for f in findings],
        "blast_radius": blast,
    }


def to_json(report: dict) -> str:
    return json.dumps(report, indent=2, sort_keys=False) + "\n"


def to_markdown(report: dict) -> str:
    meta = report["meta"]
    summary = report["summary"]
    lines: List[str] = []
    lines.append("# Code review report")
    lines.append("")
    lines.append(f"Diff: `{meta['diff']}`  ")
    lines.append(f"Reviewer: `{meta['reviewer']}`  ")
    lines.append(f"Changed: {meta['files_changed']} file(s), "
                 f"+{meta['additions']} / -{meta['deletions']} lines")
    lines.append("")

    lines.append("## Summary")
    lines.append("")
    if not summary["total"]:
        lines.append("No findings.")
    else:
        lines.append(f"{summary['total']} finding(s).")
        lines.append("")
        lines.append("| Severity | Count |")
        lines.append("| --- | --- |")
        for severity in SEVERITY_ORDER:
            count = summary["by_severity"].get(severity, 0)
            if count:
                lines.append(f"| {severity} | {count} |")
        lines.append("")
        lines.append("| Category | Count |")
        lines.append("| --- | --- |")
        for category, count in summary["by_category"].items():
            lines.append(f"| {category} | {count} |")
    lines.append("")

    lines.append("## Files changed")
    lines.append("")
    lines.append("| File | Status | + | - |")
    lines.append("| --- | --- | --- | --- |")
    for entry in meta["files"]:
        lines.append(f"| `{entry['path']}` | {entry['status']} | {entry['additions']} "
                     f"| {entry['deletions']} |")
    lines.append("")

    if report["blast_radius"]:
        lines.append("## Blast radius")
        lines.append("")
        lines.append("Functions changed by this diff, and the code that calls them.")
        lines.append("")
        for qualname, callers in report["blast_radius"].items():
            lines.append(f"- `{qualname}` is called from {len(callers)} place(s):")
            for caller in callers:
                lines.append(f"  - `{caller}`")
        lines.append("")

    lines.append("## Findings")
    lines.append("")
    if not report["findings"]:
        lines.append("Nothing to flag.")
        lines.append("")
    for finding in report["findings"]:
        where = f"`{finding['file']}:{finding['line']}`"
        if not finding["in_diff"]:
            where += " _(outside this diff)_"
        lines.append(f"### {SEVERITY_BADGE.get(finding['severity'], finding['severity'])} "
                     f"· {finding['category']} · `{finding['rule']}`")
        lines.append("")
        lines.append(f"{where}  ")
        lines.append(finding["message"])
        if finding["suggestion"]:
            lines.append("")
            lines.append(f"**Suggested fix:** {finding['suggestion']}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def write_reports(report: dict, out_prefix: str, formats: str = "both") -> List[str]:
    """Write `<prefix>.json` and/or `<prefix>.md`; returns the paths written."""
    written = []
    if formats in ("both", "json"):
        path = out_prefix + ".json"
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(to_json(report))
        written.append(path)
    if formats in ("both", "markdown", "md"):
        path = out_prefix + ".md"
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(to_markdown(report))
        written.append(path)
    return written
