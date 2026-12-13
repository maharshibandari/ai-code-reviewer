"""The offline reviewer: deterministic rules over the diff, the AST and the call graph.

No key, no network, no model. Every finding comes from a rule with a stable id, so
the same diff always produces the same report. This is the default reviewer and the
one the benchmark measures.
"""

from __future__ import annotations

import ast
import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

from ..callgraph import CallGraph, FunctionInfo
from ..diff import FileDiff
from .base import Finding, ReviewContext, Reviewer, sort_findings

SECRET_NAME = re.compile(
    r"(password|passwd|secret|token|api_?key|apikey|private_?key|credential)", re.IGNORECASE
)
SECRET_VALUE_MIN_LEN = 6
TODO_RE = re.compile(r"\b(TODO|FIXME|XXX)\b")
DEF_RE = re.compile(r"^\s*(?:async\s+)?def\s+(\w+)\s*\(")
PRINT_RE = re.compile(r"(?<![\w.])print\s*\(")
SCRIPT_PATH_HINTS = ("setup.py", "conftest.py", "manage.py", "wsgi.py", "asgi.py")


def _is_comment_or_docstring(text: str) -> bool:
    stripped = text.strip()
    return stripped.startswith("#") or stripped.startswith('"""') or stripped.startswith("'''")


def _param_names_from_def_text(text: str) -> Optional[List[str]]:
    """Pull parameter names out of a `def` line, ignoring annotations and defaults."""
    match = re.search(r"\((.*)\)", text)
    if not match:
        return None
    inner = match.group(1)
    parts, depth, current = [], 0, ""
    for ch in inner:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += ch
    if current.strip():
        parts.append(current)
    names = []
    for part in parts:
        token = part.split("=")[0].split(":")[0].strip()
        token = token.lstrip("*").strip()
        if token and token not in ("self", "cls"):
            names.append(token)
    return names


class OfflineReviewer(Reviewer):
    """Rule-based reviewer. Deterministic, offline, no dependencies."""

    name = "offline-rules"

    def review(self, context: ReviewContext) -> List[Finding]:
        findings: List[Finding] = []
        # "No test covers this" is only a fair comment in a repository that has tests.
        has_tests = any(_looks_like_test_file(f.file) for f in context.graph.functions.values())
        for file_diff in context.diff:
            if file_diff.status == "binary":
                continue
            findings.extend(self._review_file(file_diff, context, has_tests))
        return sort_findings(_dedupe(findings))

    # ------------------------------------------------------------------ per file
    def _review_file(self, file_diff: FileDiff, context: ReviewContext,
                     has_tests: bool = True) -> List[Finding]:
        path = file_diff.path
        added = dict(file_diff.added_lines())
        removed = dict(file_diff.removed_lines())
        if not added and not removed:
            return []

        findings: List[Finding] = []
        source = context.source_for(path)
        tree = None
        if source is not None:
            try:
                tree = ast.parse(source)
            except SyntaxError:
                tree = None

        if tree is not None:
            findings.extend(_ast_rules(path, tree, added, file_diff))
        findings.extend(_text_rules(path, added, file_diff))
        findings.extend(_call_graph_rules(path, tree, added, removed, file_diff, context,
                                          has_tests))
        return findings


# --------------------------------------------------------------------- text rules
def _text_rules(path: str, added: Dict[int, str], file_diff: FileDiff) -> List[Finding]:
    findings: List[Finding] = []
    for line_no, text in sorted(added.items()):
        stripped = text.strip()
        if not stripped:
            continue
        if re.match(r"^except\s*:", stripped):
            findings.append(Finding(
                file=path, line=line_no, severity="high", category="bug", rule="BUG001",
                message="Bare `except:` catches everything, including KeyboardInterrupt and "
                        "SystemExit, and hides the real error type.",
                suggestion="Catch the specific exception you expect, e.g. `except ValueError:`.",
            ))
        if re.search(r"[!=]=\s*None\b", stripped):
            findings.append(Finding(
                file=path, line=line_no, severity="low", category="maintainability",
                rule="BUG004",
                message="Comparing to None with `==` calls a custom `__eq__` and is not "
                        "the identity check you mean.",
                suggestion="Use `is None` / `is not None`.",
            ))
        if re.search(r"\b(eval|exec)\s*\(", stripped):
            findings.append(Finding(
                file=path, line=line_no, severity="critical", category="security",
                rule="SEC001",
                message="`eval`/`exec` runs arbitrary code from a string. If any part of "
                        "that string comes from outside the program, it is remote code execution.",
                suggestion="Parse the value explicitly (`json.loads`, `ast.literal_eval`, "
                           "`int()`) instead of evaluating it.",
            ))
        if re.search(r"shell\s*=\s*True", stripped):
            findings.append(Finding(
                file=path, line=line_no, severity="high", category="security", rule="SEC002",
                message="`shell=True` passes the string to a shell, so any interpolated "
                        "value can inject a second command.",
                suggestion="Pass an argument list and leave shell=False.",
            ))
        if re.search(r"\bos\.system\s*\(", stripped):
            findings.append(Finding(
                file=path, line=line_no, severity="high", category="security", rule="SEC004",
                message="`os.system` runs a shell command and cannot report failure "
                        "properly; the return code is a wait status.",
                suggestion="Use `subprocess.run([...], check=True)`.",
            ))
        if re.search(r"verify\s*=\s*False", stripped):
            findings.append(Finding(
                file=path, line=line_no, severity="high", category="security", rule="SEC005",
                message="TLS verification turned off: the connection can be intercepted.",
                suggestion="Remove `verify=False`; fix the certificate or trust store instead.",
            ))
        if re.search(r"\bis\s+(?!not\b)(?:[-+]?\d|'|\")", stripped):
            findings.append(Finding(
                file=path, line=line_no, severity="low", category="bug", rule="BUG007",
                message="`is` compares identity, not value. Small ints and interned "
                        "strings make this pass in tests and fail in production.",
                suggestion="Use `==` for values; keep `is` for None/True/False.",
            ))
        if PRINT_RE.search(stripped) and not _is_comment_or_docstring(stripped):
            name = path.rsplit("/", 1)[-1]
            if not file_diff.is_test and name not in SCRIPT_PATH_HINTS and not path.startswith("scripts/"):
                findings.append(Finding(
                    file=path, line=line_no, severity="low", category="maintainability",
                    rule="MAINT001",
                    message="`print` in library code cannot be filtered or redirected by "
                            "the caller.",
                    suggestion="Use the `logging` module at the right level.",
                ))
        if TODO_RE.search(stripped) and _is_comment_or_docstring(stripped):
            findings.append(Finding(
                file=path, line=line_no, severity="info", category="maintainability",
                rule="MAINT002",
                message="This change adds a TODO/FIXME to the code base.",
                suggestion="Link it to an issue, or finish the work before merging.",
            ))
    return findings


# ---------------------------------------------------------------------- AST rules
def _parents(tree: ast.AST) -> Dict[ast.AST, ast.AST]:
    mapping: Dict[ast.AST, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            mapping[child] = node
    return mapping


def _ast_rules(path: str, tree: ast.AST, added: Dict[int, str],
               file_diff: FileDiff) -> List[Finding]:
    findings: List[Finding] = []
    parents = _parents(tree)

    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            if node.type is None:
                continue        # reported by the text rule, which also sees unparsable files
            body_is_pass = all(isinstance(stmt, ast.Pass) for stmt in node.body)
            if body_is_pass and node.lineno in added:
                findings.append(Finding(
                    file=path, line=node.lineno, severity="medium", category="bug",
                    rule="BUG002",
                    message="This handler swallows the exception and continues as if "
                            "nothing happened.",
                    suggestion="Log it and re-raise, or handle the specific failure "
                               "and return a clear result.",
                ))
        elif isinstance(node, ast.Try) and node.finalbody:
            if any(isinstance(stmt, ast.Return) for stmt in node.finalbody):
                ret = next(s for s in node.finalbody if isinstance(s, ast.Return))
                if ret.lineno in added or node.lineno in added:
                    findings.append(Finding(
                        file=path, line=ret.lineno, severity="high", category="bug",
                        rule="BUG006",
                        message="A `return` inside `finally` discards any exception or "
                                "return value from the `try` block.",
                        suggestion="Move the cleanup into a `with` block or set a variable "
                                   "and return after the `try`.",
                    ))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "open" and node.lineno in added:
                if not _inside_with(node, parents):
                    findings.append(Finding(
                        file=path, line=node.lineno, severity="low",
                        category="maintainability", rule="BUG008",
                        message="File opened without a context manager, so it leaks on "
                                "any exception before `close()`.",
                        suggestion="Use `with open(...) as fh:`.",
                    ))
        elif isinstance(node, ast.Assign) and node.lineno in added:
            findings.extend(_secret_assignments(path, node))

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # A function that returns a value on one path and None on another forces
            # every caller to handle two shapes. Report it once, at the None return.
            if _inconsistent_returns(node):
                returns = [n for n in ast.walk(node) if isinstance(n, ast.Return)]
                bare = [r for r in returns if r.value is None]
                if bare and any(r.lineno in added for r in returns):
                    findings.append(Finding(
                        file=path, line=bare[0].lineno, severity="medium", category="bug",
                        rule="BUG005",
                        message=f"`{node.name}` returns a value on some paths and None on "
                                "others, so every caller has to handle two shapes.",
                        suggestion="Return a value or None on every path, and say which in "
                                   "the docstring.",
                    ))
            for default in list(node.args.defaults) + [d for d in node.args.kw_defaults if d]:
                if _is_mutable_literal(default):
                    if node.lineno in added or getattr(default, "lineno", -1) in added:
                        findings.append(Finding(
                            file=path, line=node.lineno, severity="high", category="bug",
                            rule="BUG003",
                            message=f"Default argument `{ast.unparse(default)}` in "
                                    f"`{node.name}` is created once and shared by every "
                                    "call, so mutations leak between calls.",
                            suggestion="Default to None and build the container inside "
                                       "the function.",
                        ))
                        break
    return findings


def _is_mutable_literal(node: ast.AST) -> bool:
    if isinstance(node, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)):
        return True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        return node.func.id in ("list", "dict", "set", "bytearray")
    return False


def _enclosing_function(node: ast.AST, parents: Dict[ast.AST, ast.AST]) -> Optional[ast.AST]:
    current = parents.get(node)
    while current is not None:
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return current
        current = parents.get(current)
    return None


def _inconsistent_returns(func: ast.AST) -> bool:
    returns = [n for n in ast.walk(func) if isinstance(n, ast.Return)]
    if len(returns) < 2:
        return False
    has_value = any(r.value is not None for r in returns)
    has_bare = any(r.value is None for r in returns)
    return has_value and has_bare


def _inside_with(node: ast.AST, parents: Dict[ast.AST, ast.AST]) -> bool:
    current = parents.get(node)
    while current is not None:
        if isinstance(current, (ast.With, ast.AsyncWith)):
            return True
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)):
            return False
        current = parents.get(current)
    return False


def _looks_like_secret_name(name: str, value: str) -> bool:
    if SECRET_NAME.search(name):
        return True
    # `SOMETHING_KEY = "<long opaque string>"` is a key, unless it is a short label.
    return name.lower().endswith("key") and len(value) >= 16 and " " not in value


def _secret_assignments(path: str, node: ast.Assign) -> List[Finding]:
    out: List[Finding] = []
    if not isinstance(node.value, ast.Constant) or not isinstance(node.value.value, str):
        return out
    if len(node.value.value) < SECRET_VALUE_MIN_LEN:
        return out
    for target in node.targets:
        if isinstance(target, ast.Name) and _looks_like_secret_name(target.id, node.value.value):
            out.append(Finding(
                file=path, line=node.lineno, severity="high", category="security",
                rule="SEC003",
                message=f"`{target.id}` is assigned a string literal in source. Secrets "
                        "in the repository end up in history, forks and clones.",
                suggestion="Read it from the environment or a secret store, and rotate "
                           "the value if this was ever pushed.",
            ))
            break
    return out


# --------------------------------------------------------------- call graph rules
def _call_graph_rules(path: str, tree: Optional[ast.AST], added: Dict[int, str],
                      removed: Dict[int, str], file_diff: FileDiff,
                      context: ReviewContext, has_tests: bool = True) -> List[Finding]:
    """Rules that need to know who calls what, not just what a line says."""
    findings: List[Finding] = []
    graph = context.graph
    if not added and not removed:
        return findings

    for func in graph.functions_touching(path, set(added)):
        callers = graph.callers_of(func.qualname)
        arity_findings: List[Finding] = []
        for site in callers:
            if site.fits(func):
                continue
            arity_findings.append(Finding(
                file=_caller_file(graph, site.caller, path), line=site.lineno,
                severity="high", category="api", rule="API002",
                message=f"`{func.name}` now takes {func.required_params} required "
                        f"argument(s) ({', '.join(func.params) or 'none'}), but this call "
                        f"passes {site.n_positional}.",
                suggestion="Update this call site, or give the new parameter a default.",
                in_diff=False,
            ))
        findings.extend(arity_findings)

        old_params = _old_signature(removed, func.name)
        if old_params is not None and old_params != func.params and not arity_findings:
            findings.append(Finding(
                file=path, line=func.lineno, severity="info", category="api",
                rule="API001",
                message=f"Signature of `{func.name}` changed from ({', '.join(old_params)}) "
                        f"to ({', '.join(func.params)}); {len(callers)} call site(s) in "
                        "this tree.",
                suggestion="Check every caller still passes what the function now expects.",
            ))

        if (has_tests and func.lineno in added and not func.name.startswith("_")
                and not _has_test(graph, func)):
            findings.append(Finding(
                file=path, line=func.lineno, severity="low", category="testing",
                rule="TEST001",
                message=f"`{func.name}` is new or changed and no test in this tree calls it.",
                suggestion="Add a test that fails without this change.",
            ))

    # Functions deleted by the change that something still calls.
    for _, text in sorted(removed.items()):
        match = DEF_RE.match(text)
        if not match:
            continue
        name = match.group(1)
        if any(f.name == name for f in graph.functions.values()):
            continue                       # still defined somewhere: a move, not a deletion
        for site in graph.call_sites_named(name):
            if site.is_attribute and not site.is_self_call:
                continue
            findings.append(Finding(
                file=_caller_file(graph, site.caller, path), line=site.lineno,
                severity="critical", category="api", rule="API003",
                message=f"`{name}` was removed from {path}, but this code still calls it.",
                suggestion="Update this call site or restore the function.",
                in_diff=False,
            ))
    return findings


def _old_signature(removed: Dict[int, str], name: str) -> Optional[List[str]]:
    for _, text in sorted(removed.items()):
        match = DEF_RE.match(text)
        if match and match.group(1) == name:
            return _param_names_from_def_text(text)
    return None


def _caller_file(graph: CallGraph, caller_qualname: str, default: str) -> str:
    info = graph.functions.get(caller_qualname)
    return info.file if info else default


def _has_test(graph: CallGraph, func: FunctionInfo) -> bool:
    for qualname, info in graph.functions.items():
        if not _looks_like_test_file(info.file):
            continue
        for site in info.calls:
            if site.callee_name == func.name:
                return True
    return False


def _looks_like_test_file(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return (path.startswith("tests/") or "/tests/" in f"/{path}"
            or name.startswith("test_") or name.endswith("_test.py"))


def _dedupe(findings: Iterable[Finding]) -> List[Finding]:
    seen: Set[Tuple[str, str, int]] = set()
    out: List[Finding] = []
    for f in findings:
        key = (f.rule, f.file, f.line)
        if key in seen:
            continue
        seen.add(key)
        out.append(f)
    return out
