import pytest

BASE = {"app.py": '"""Module."""\n\n\ndef run(value):\n    return value\n'}


def changed(extra: str) -> dict:
    return {"app.py": BASE["app.py"] + "\n\n" + extra}


@pytest.mark.parametrize("snippet,rule", [
    ("def f():\n    try:\n        pass\n    except:\n        pass\n", "BUG001"),
    ("def f():\n    try:\n        pass\n    except ValueError:\n        pass\n", "BUG002"),
    ("def f(item, bucket=[]):\n    bucket.append(item)\n", "BUG003"),
    ("def f(x):\n    if x == None:\n        return 1\n", "BUG004"),
    ("def f(x):\n    try:\n        return x\n    finally:\n        return None\n", "BUG006"),
    ("def f(x):\n    if x is 3:\n        return 1\n", "BUG007"),
    ("def f(path):\n    handle = open(path)\n    return handle\n", "BUG008"),
    ('def f(text):\n    return eval(text)\n', "SEC001"),
    ('def f(cmd):\n    import subprocess\n    return subprocess.run(cmd, shell=True)\n', "SEC002"),
    ('API_TOKEN = "abcdef123456"\n', "SEC003"),
    ("def f(cmd):\n    import os\n    return os.system(cmd)\n", "SEC004"),
    ("def f(session):\n    return session.get('https://x', verify=False)\n", "SEC005"),
    ("def f(order):\n    print('debug', order)\n", "MAINT001"),
    ("def f():\n    # TODO: handle empty input\n    return 1\n", "MAINT002"),
])
def test_each_rule_fires_on_a_small_change(reviewer, snippet, rule):
    findings = reviewer(BASE, changed(snippet))
    assert rule in {f.rule for f in findings}


def test_inconsistent_returns_are_reported_once(reviewer):
    findings = reviewer(BASE, changed(
        "def validate(record):\n    if not record:\n        return\n"
        "    return record['id']\n"))
    bug005 = [f for f in findings if f.rule == "BUG005"]
    assert len(bug005) == 1
    assert bug005[0].line == 10


def test_clean_code_produces_nothing(reviewer):
    clean = {
        "app.py": '''"""Module."""
import logging

LOG = logging.getLogger(__name__)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def describe(value):
    if value is None:
        return "missing"
    return str(value)
'''
    }
    findings = reviewer(BASE, clean)
    assert findings == []


def test_arity_change_is_caught_at_the_call_site(reviewer):
    before = {
        "fmt.py": "def show(value, digits=2):\n    return f'{value:.{digits}f}'\n",
        "use.py": "from fmt import show\n\n\ndef render(v):\n    return show(v)\n",
    }
    after = dict(before)
    after["fmt.py"] = "def show(value, digits):\n    return f'{value:.{digits}f}'\n"
    findings = reviewer(before, after)
    arity = [f for f in findings if f.rule == "API002"]
    assert len(arity) == 1
    assert arity[0].file == "use.py" and arity[0].line == 5
    assert arity[0].in_diff is False
    assert arity[0].severity == "high"


def test_removed_function_is_caught_where_it_is_still_called(reviewer):
    before = {
        "util.py": "def slug(value):\n    return value.strip().lower()\n",
        "app.py": "from util import slug\n\n\ndef run(v):\n    return slug(v)\n",
    }
    after = dict(before)
    after["util.py"] = "def other(value):\n    return value\n"
    findings = reviewer(before, after)
    removed = [f for f in findings if f.rule == "API003"]
    assert len(removed) == 1
    assert removed[0].file == "app.py" and removed[0].line == 5
    assert removed[0].severity == "critical"


def test_missing_test_rule_needs_a_repository_with_tests(reviewer):
    before = {"app.py": BASE["app.py"]}
    after = {"app.py": BASE["app.py"] + "\n\ndef brand_new(x):\n    return x + 1\n"}
    assert "TEST001" not in {f.rule for f in reviewer(before, after)}

    with_tests = dict(after)
    with_tests["tests/test_app.py"] = "from app import run\n\n\ndef test_run():\n    assert run(1) == 1\n"
    rules = {f.rule for f in reviewer(before, with_tests)}
    assert "TEST001" in rules


def test_findings_are_sorted_by_severity(reviewer):
    findings = reviewer(BASE, changed(
        "def f(x):\n    if x == None:\n        return eval(x)\n"))
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    assert [order[f.severity] for f in findings] == sorted(order[f.severity] for f in findings)
