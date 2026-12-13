"""A hosted-model reviewer behind the same interface as the offline one.

This is the plug-in point for a real provider: any OpenAI-compatible
`/chat/completions` endpoint works, including a local server. It is never used by
the tests or by CI, and the repository ships no key.

    export AI_REVIEWER_API_KEY=...          # your key, not committed
    python -m ai_code_reviewer review --diff change.diff --repo . \
        --reviewer openai --model gpt-4o-mini

The model is asked for JSON findings in the same shape the rules produce, so the
report renderer does not care which reviewer ran.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import List

from .base import CATEGORIES, SEVERITIES, Finding, ReviewContext, Reviewer

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"

SYSTEM_PROMPT = """You review a git diff the way a careful senior engineer would.
Report only real problems: bugs, security issues, broken API contracts, missing
tests for new behaviour. Do not report style preferences.
Answer with JSON only, shaped exactly like:
{"findings": [{"file": "path/in/repo.py", "line": 12, "severity": "high",
  "category": "bug", "rule": "LLM001", "message": "...", "suggestion": "..."}]}
severity is one of %s. category is one of %s. Use the line number in the new file.
""" % (", ".join(SEVERITIES), ", ".join(CATEGORIES))


class OpenAICompatibleReviewer(Reviewer):
    """Posts the diff to a chat-completions endpoint and parses the answer."""

    name = "openai-compatible"

    def __init__(self, model: str = DEFAULT_MODEL, base_url: str = DEFAULT_BASE_URL,
                 api_key_env: str = "AI_REVIEWER_API_KEY", timeout: int = 60) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self.timeout = timeout

    @classmethod
    def available(cls) -> bool:
        return bool(os.environ.get("AI_REVIEWER_API_KEY"))

    def _api_key(self) -> str:
        key = os.environ.get(self.api_key_env)
        if not key:
            raise RuntimeError(
                f"{self.api_key_env} is not set. The offline reviewer needs no key: "
                "omit --reviewer to use it."
            )
        return key

    def build_prompt(self, context: ReviewContext) -> str:
        parts: List[str] = []
        for file_diff in context.diff:
            parts.append(f"--- {file_diff.path} ({file_diff.status}) ---")
            for hunk in file_diff.hunks:
                parts.append(hunk.header)
                for line in hunk.lines:
                    marker = {"added": "+", "removed": "-"}.get(line.kind, " ")
                    parts.append(f"{marker}{line.text}")
        blast = []
        for file_diff in context.diff:
            for func in context.graph.functions_touching(file_diff.path,
                                                         file_diff.added_line_numbers()):
                callers = context.graph.callers_of(func.qualname)
                if callers:
                    blast.append(f"{func.qualname} is called from "
                                 f"{len(callers)} place(s): "
                                 + ", ".join(f"{s.caller}:{s.lineno}" for s in callers))
        if blast:
            parts.append("\nCall graph context:")
            parts.extend(blast)
        return "\n".join(parts)

    def review(self, context: ReviewContext) -> List[Finding]:
        payload = {
            "model": self.model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": self.build_prompt(context)},
            ],
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self._api_key()}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:      # pragma: no cover - needs network
            raise RuntimeError(f"review request failed: {exc}") from exc
        content = body["choices"][0]["message"]["content"]
        return self.parse_findings(content)

    @staticmethod
    def parse_findings(content: str) -> List[Finding]:
        """Turn the model's JSON answer into Findings, skipping anything malformed."""
        text = content.strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            text = text.split("\n", 1)[1] if "\n" in text else text
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return []
        findings: List[Finding] = []
        for item in payload.get("findings", []):
            try:
                findings.append(Finding(
                    file=str(item["file"]),
                    line=int(item.get("line", 0)),
                    severity=str(item.get("severity", "medium")),
                    category=str(item.get("category", "bug")),
                    rule=str(item.get("rule", "LLM001")),
                    message=str(item.get("message", "")),
                    suggestion=str(item.get("suggestion", "")),
                ))
            except (KeyError, ValueError, TypeError):
                continue
        return findings
