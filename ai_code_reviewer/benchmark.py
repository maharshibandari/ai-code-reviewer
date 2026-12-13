"""Score the reviewer against a labelled corpus.

Each case is a directory with:

    change.diff     the change under review
    after/          the tree with the change applied
    labels.json     {"issues": [{"file", "line", "rule", "note"}]}

A finding counts as a hit when it lands on the labelled file and line and carries
the labelled rule id. Everything else it reports is a false positive; every label it
does not hit is a miss. The numbers this prints are the numbers in the README.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .callgraph import CallGraph
from .diff import parse_diff
from .reviewers import get_reviewer
from .reviewers.base import Finding, ReviewContext


@dataclass
class Label:
    file: str
    line: int
    rule: str
    note: str = ""


@dataclass
class Case:
    case_id: str
    directory: str
    diff_text: str
    root: str
    labels: List[Label] = field(default_factory=list)


@dataclass
class CaseResult:
    case_id: str
    expected: int
    hits: int
    false_positives: int
    missed: List[Label] = field(default_factory=list)
    spurious: List[Finding] = field(default_factory=list)
    findings: List[Finding] = field(default_factory=list)


@dataclass
class CorpusResult:
    cases: List[CaseResult] = field(default_factory=list)
    per_rule: Dict[str, Dict[str, int]] = field(default_factory=dict)

    @property
    def total_expected(self) -> int:
        return sum(c.expected for c in self.cases)

    @property
    def total_hits(self) -> int:
        return sum(c.hits for c in self.cases)

    @property
    def total_false_positives(self) -> int:
        return sum(c.false_positives for c in self.cases)

    @property
    def total_missed(self) -> int:
        return sum(len(c.missed) for c in self.cases)

    @property
    def precision(self) -> float:
        reported = self.total_hits + self.total_false_positives
        return self.total_hits / reported if reported else 0.0

    @property
    def recall(self) -> float:
        return self.total_hits / self.total_expected if self.total_expected else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0


def load_corpus(directory: str) -> List[Case]:
    cases: List[Case] = []
    for name in sorted(os.listdir(directory)):
        case_dir = os.path.join(directory, name)
        diff_path = os.path.join(case_dir, "change.diff")
        labels_path = os.path.join(case_dir, "labels.json")
        if not (os.path.isdir(case_dir) and os.path.isfile(diff_path)):
            continue
        with open(diff_path, "r", encoding="utf-8") as fh:
            diff_text = fh.read()
        labels: List[Label] = []
        if os.path.isfile(labels_path):
            with open(labels_path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
            for item in payload.get("issues", []):
                labels.append(Label(file=item["file"], line=int(item["line"]),
                                    rule=item.get("rule", "*"), note=item.get("note", "")))
        cases.append(Case(case_id=name, directory=case_dir, diff_text=diff_text,
                          root=os.path.join(case_dir, "after"), labels=labels))
    return cases


def _same_file(a: str, b: str) -> bool:
    return a == b or a.endswith("/" + b) or b.endswith("/" + a)


def evaluate_case(case: Case, reviewer_name: str = "offline") -> CaseResult:
    files = parse_diff(case.diff_text)
    sources = {}
    for file_diff in files:
        full = os.path.join(case.root, file_diff.path)
        if os.path.isfile(full):
            with open(full, "r", encoding="utf-8") as fh:
                sources[file_diff.path] = fh.read()
    graph = CallGraph.build(case.root)
    context = ReviewContext(diff=files, graph=graph, root=case.root, sources=sources)
    findings = get_reviewer(reviewer_name).review(context)

    unmatched = list(findings)
    hits = 0
    missed: List[Label] = []
    for label in case.labels:
        match: Optional[Finding] = None
        for finding in unmatched:
            if not _same_file(finding.file, label.file):
                continue
            if finding.line != label.line:
                continue
            if label.rule not in ("*", finding.rule):
                continue
            match = finding
            break
        if match is None:
            missed.append(label)
        else:
            unmatched.remove(match)
            hits += 1

    return CaseResult(case_id=case.case_id, expected=len(case.labels), hits=hits,
                      false_positives=len(unmatched), missed=missed, spurious=unmatched,
                      findings=findings)


def evaluate_corpus(directory: str, reviewer_name: str = "offline") -> CorpusResult:
    result = CorpusResult()
    for case in load_corpus(directory):
        case_result = evaluate_case(case, reviewer_name)
        result.cases.append(case_result)
        for label in case.labels:
            bucket = result.per_rule.setdefault(label.rule, {"expected": 0, "hit": 0})
            bucket["expected"] += 1
            if label not in case_result.missed:
                bucket["hit"] += 1
    return result


def render_json(result: CorpusResult) -> str:
    payload = {
        "expected": result.total_expected,
        "hits": result.total_hits,
        "missed": result.total_missed,
        "false_positives": result.total_false_positives,
        "precision": round(result.precision, 4),
        "recall": round(result.recall, 4),
        "f1": round(result.f1, 4),
        "per_rule": result.per_rule,
        "cases": [
            {
                "case": c.case_id,
                "expected": c.expected,
                "hits": c.hits,
                "false_positives": c.false_positives,
                "missed": [label.__dict__ for label in c.missed],
                "spurious": [f.to_dict() for f in c.spurious],
            }
            for c in result.cases
        ],
    }
    return json.dumps(payload, indent=2) + "\n"


def render_markdown(result: CorpusResult) -> str:
    lines: List[str] = []
    lines.append("## Overall")
    lines.append("")
    lines.append("| Cases | Labelled issues | Found | Missed | False positives "
                 "| Precision | Recall | F1 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    lines.append(f"| {len(result.cases)} | {result.total_expected} | {result.total_hits} "
                 f"| {result.total_missed} | {result.total_false_positives} "
                 f"| {result.precision:.2f} | {result.recall:.2f} | {result.f1:.2f} |")
    lines.append("")
    lines.append("## Per rule")
    lines.append("")
    lines.append("| Rule | Labelled | Found |")
    lines.append("| --- | --- | --- |")
    for rule in sorted(result.per_rule):
        bucket = result.per_rule[rule]
        lines.append(f"| `{rule}` | {bucket['expected']} | {bucket['hit']} |")
    lines.append("")
    lines.append("## Per case")
    lines.append("")
    lines.append("| Case | Labelled | Found | Missed | False positives |")
    lines.append("| --- | --- | --- | --- | --- |")
    for case in result.cases:
        lines.append(f"| {case.case_id} | {case.expected} | {case.hits} "
                     f"| {len(case.missed)} | {case.false_positives} |")
    lines.append("")
    lines.append("## What it missed")
    lines.append("")
    any_miss = False
    for case in result.cases:
        for label in case.missed:
            any_miss = True
            note = f" - {label.note}" if label.note else ""
            lines.append(f"- `{case.case_id}` {label.file}:{label.line} "
                         f"({label.rule}){note}")
    if not any_miss:
        lines.append("Nothing.")
    lines.append("")
    lines.append("## False positives")
    lines.append("")
    any_fp = False
    for case in result.cases:
        for finding in case.spurious:
            any_fp = True
            lines.append(f"- `{case.case_id}` {finding.file}:{finding.line} "
                         f"({finding.rule}) {finding.message}")
    if not any_fp:
        lines.append("None.")
    return "\n".join(lines).rstrip() + "\n"
