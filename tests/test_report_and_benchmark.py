import json

from ai_code_reviewer.benchmark import CaseResult, CorpusResult, evaluate_corpus, render_markdown
from ai_code_reviewer.callgraph import CallGraph
from ai_code_reviewer.diff import parse_diff
from ai_code_reviewer.report import build_report, to_json, to_markdown
from ai_code_reviewer.reviewers.base import Finding
from tests.conftest import make_diff, write_tree


def _report(tmp_path):
    before = {"app.py": "def run():\n    return 1\n"}
    after = {"app.py": "def run():\n    try:\n        return 1\n    except:\n        return 2\n"}
    write_tree(tmp_path, after)
    diff = parse_diff(make_diff(before, after))
    graph = CallGraph.build(str(tmp_path))
    findings = [Finding(file="app.py", line=4, severity="high", category="bug",
                        rule="BUG001", message="Bare except.", suggestion="Name it.")]
    return build_report(diff, findings, graph, "offline-rules", [],
                        source_label="change.diff")


def test_json_report_shape(tmp_path):
    payload = json.loads(to_json(_report(tmp_path)))
    assert payload["meta"]["files_changed"] == 1
    assert payload["meta"]["additions"] == 4
    assert payload["summary"]["total"] == 1
    assert payload["summary"]["by_severity"] == {"high": 1}
    assert payload["findings"][0]["rule"] == "BUG001"


def test_markdown_report_has_the_sections(tmp_path):
    text = to_markdown(_report(tmp_path))
    for heading in ("# Code review report", "## Summary", "## Files changed", "## Findings"):
        assert heading in text
    assert "`app.py:4`" in text
    assert "**Suggested fix:**" in text


def test_markdown_flags_findings_outside_the_diff(tmp_path):
    report = _report(tmp_path)
    report["findings"][0]["in_diff"] = False
    assert "outside this diff" in to_markdown(report)


def test_benchmark_counts_hits_misses_and_false_positives(tmp_path):
    case_dir = tmp_path / "case-a"
    before = {"app.py": "x = 1\n"}
    after = {"app.py": "x = 1\ny = eval('2')\n"}
    write_tree(case_dir / "after", after)
    (case_dir / "change.diff").write_text(make_diff(before, after))
    (case_dir / "labels.json").write_text(json.dumps({"issues": [
        {"file": "app.py", "line": 2, "rule": "SEC001"}]}))

    result = evaluate_corpus(str(tmp_path))
    assert result.total_expected == 1
    assert result.total_hits == 1
    assert result.total_false_positives == 0
    assert result.precision == 1.0 and result.recall == 1.0
    assert "| 1 |" in render_markdown(result)


def test_benchmark_scores_a_miss_as_zero_recall():
    result = CorpusResult(cases=[CaseResult(case_id="c", expected=1, hits=0,
                                            false_positives=1)])
    assert result.recall == 0.0
    assert result.precision == 0.0
    assert result.f1 == 0.0
