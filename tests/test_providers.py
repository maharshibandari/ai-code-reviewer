import pytest

from ai_code_reviewer.reviewers import get_reviewer
from ai_code_reviewer.reviewers.base import Finding
from ai_code_reviewer.reviewers.openai_compatible import OpenAICompatibleReviewer


def test_unknown_reviewer_name_is_rejected():
    with pytest.raises(ValueError):
        get_reviewer("does-not-exist")


def test_offline_is_the_default_and_needs_no_key(monkeypatch):
    monkeypatch.delenv("AI_REVIEWER_API_KEY", raising=False)
    reviewer = get_reviewer("offline")
    assert reviewer.name == "offline-rules"
    assert reviewer.available() is True


def test_hosted_reviewer_explains_the_missing_key(monkeypatch):
    monkeypatch.delenv("AI_REVIEWER_API_KEY", raising=False)
    reviewer = OpenAICompatibleReviewer()
    assert reviewer.available() is False
    with pytest.raises(RuntimeError) as exc:
        reviewer._api_key()
    assert "AI_REVIEWER_API_KEY" in str(exc.value)
    assert "offline" in str(exc.value)


def test_hosted_reviewer_parses_fenced_json():
    content = '```json\n{"findings": [{"file": "a.py", "line": 3, "severity": "high",' \
              ' "category": "bug", "rule": "LLM001", "message": "m", "suggestion": "s"}]}\n```'
    findings = OpenAICompatibleReviewer.parse_findings(content)
    assert len(findings) == 1 and findings[0].line == 3


def test_hosted_reviewer_skips_malformed_items():
    content = '{"findings": [{"file": "a.py", "line": 1, "severity": "nope",' \
              ' "category": "bug", "rule": "X", "message": "m"}, {"line": 5, "severity": "high"}]}'
    assert OpenAICompatibleReviewer.parse_findings(content) == []


def test_hosted_reviewer_returns_nothing_on_garbage():
    assert OpenAICompatibleReviewer.parse_findings("not json at all") == []
