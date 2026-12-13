"""Build a call graph of a Python tree so a change's blast radius is known.

The graph answers one question well: *if this function changed, who calls it?*
That is what turns "this diff edits 12 lines" into "this diff edits a function that
nine other functions depend on, and two of those calls no longer match its
signature".
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Set

SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", "build", "dist",
             ".pytest_cache", ".mypy_cache"}


@dataclass
class CallSite:
    """A place in the code where something is called."""

    callee_name: str
    lineno: int
    n_positional: int
    n_keywords: int
    has_star: bool
    caller: str = ""                # qualname of the function containing the call
    is_self_call: bool = False
    is_attribute: bool = False      # written as obj.method(...) rather than name(...)

    def fits(self, func: "FunctionInfo") -> bool:
        """Could this call site legally call `func` after the change?"""
        if self.has_star:
            return True
        if func.has_varargs:
            return self.n_positional >= func.required_params
        if self.n_positional < func.required_params:
            return False
        return self.n_positional <= len(func.params)


@dataclass
class FunctionInfo:
    qualname: str
    name: str
    file: str
    lineno: int
    end_lineno: int
    params: List[str] = field(default_factory=list)
    required_params: int = 0
    is_method: bool = False
    class_name: Optional[str] = None
    has_varargs: bool = False
    decorators: List[str] = field(default_factory=list)
    calls: List[CallSite] = field(default_factory=list)

    @property
    def signature(self) -> str:
        return f"{self.name}({', '.join(self.params)})"


def _collect_params(node: ast.AST) -> tuple:
    args = node.args
    names = [a.arg for a in list(getattr(args, "posonlyargs", [])) + list(args.args)]
    if args.vararg:
        names.append("*" + args.vararg.arg)
    names += [a.arg for a in args.kwonlyargs]
    if args.kwarg:
        names.append("**" + args.kwarg.arg)
    positional = [a.arg for a in list(getattr(args, "posonlyargs", [])) + list(args.args)]
    required = len(positional) - len(args.defaults)
    return names, positional, required, bool(args.vararg)


class _FunctionCollector(ast.NodeVisitor):
    """Walks a module and records every function and the calls made inside it."""

    def __init__(self, file: str) -> None:
        self.file = file
        self.functions: List[FunctionInfo] = []
        self.stack: List[str] = []
        self.class_stack: List[str] = []

    def _visit_function(self, node) -> None:
        names, positional, required, has_varargs = _collect_params(node)
        class_name = self.class_stack[-1] if self.class_stack else None
        is_method = bool(self.class_stack)
        if is_method and positional and positional[0] in ("self", "cls"):
            positional = positional[1:]
            names = [n for n in names if n not in ("self", "cls")]
            required = max(0, required - 1)
        qualname = ".".join(self.stack + [node.name])
        info = FunctionInfo(
            qualname=qualname,
            name=node.name,
            file=self.file,
            lineno=node.lineno,
            end_lineno=getattr(node, "end_lineno", node.lineno),
            params=positional,
            required_params=required,
            is_method=is_method,
            class_name=class_name,
            has_varargs=has_varargs,
            decorators=[ast.unparse(d) for d in node.decorator_list],
        )
        self.functions.append(info)

        # Walk the body with this function as the current caller.
        self.stack.append(node.name)
        for child in ast.walk(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(child, ast.Call):
                callee = _callee_name(child.func)
                if callee is None:
                    continue
                has_star = any(isinstance(a, ast.Starred) for a in child.args) or any(
                    k.arg is None for k in child.keywords)
                info.calls.append(CallSite(
                    callee_name=callee,
                    lineno=getattr(child, "lineno", node.lineno),
                    n_positional=len(child.args),
                    n_keywords=len([k for k in child.keywords if k.arg]),
                    has_star=has_star,
                    caller=qualname,
                    is_self_call=_is_self_call(child.func),
                    is_attribute=isinstance(child.func, ast.Attribute),
                ))
        self.stack.pop()

        # Recurse into nested defs and methods, with the enclosing scope on the stack.
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._visit_function(child)
            elif isinstance(child, ast.ClassDef):
                self.class_stack.append(child.name)
                for sub in ast.iter_child_nodes(child):
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        self._visit_function(sub)
                self.class_stack.pop()

    def visit_FunctionDef(self, node) -> None:      # noqa: N802 - ast API
        if self.stack:
            return          # handled by the enclosing function's recursion
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node) -> None:  # noqa: N802 - ast API
        self.visit_FunctionDef(node)

    def visit_ClassDef(self, node) -> None:          # noqa: N802 - ast API
        if self.stack:
            return
        self.class_stack.append(node.name)
        for sub in ast.iter_child_nodes(node):
            if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._visit_function(sub)
            elif isinstance(sub, ast.ClassDef):
                self.class_stack.append(sub.name)
                for subsub in ast.iter_child_nodes(sub):
                    if isinstance(subsub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        self._visit_function(subsub)
                self.class_stack.pop()
        self.class_stack.pop()


def _callee_name(node: ast.AST) -> Optional[str]:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _is_self_call(node: ast.AST) -> bool:
    return (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
            and node.value.id in ("self", "cls"))


def iter_python_files(root: str) -> List[str]:
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.endswith(".py"):
                out.append(os.path.relpath(os.path.join(dirpath, name), root))
    return out


class CallGraph:
    """Definitions, call sites, and the resolution between them."""

    def __init__(self) -> None:
        self.functions: Dict[str, FunctionInfo] = {}
        self.by_simple_name: Dict[str, List[str]] = {}
        self.parse_errors: Dict[str, str] = {}
        self._callers: Dict[str, List[CallSite]] = {}
        self._sites_by_name: Dict[str, List[CallSite]] = {}

    # ------------------------------------------------------------------ build
    @classmethod
    def build(cls, root: str, files: Optional[Iterable[str]] = None) -> "CallGraph":
        graph = cls()
        targets = list(files) if files is not None else iter_python_files(root)
        for rel in targets:
            path = os.path.join(root, rel)
            try:
                source = open(path, "r", encoding="utf-8").read()
                tree = ast.parse(source)
            except (OSError, SyntaxError, UnicodeDecodeError) as exc:
                graph.parse_errors[rel] = str(exc)
                continue
            collector = _FunctionCollector(rel)
            collector.visit(tree)
            for info in collector.functions:
                graph.functions[info.qualname] = info
                graph.by_simple_name.setdefault(info.name, []).append(info.qualname)
        graph._index_callers()
        return graph

    def _index_callers(self) -> None:
        for info in self.functions.values():
            for site in info.calls:
                self._sites_by_name.setdefault(site.callee_name, []).append(site)
                target = self.resolve(site, caller=info)
                if target is not None:
                    self._callers.setdefault(target, []).append(site)

    # -------------------------------------------------------------- resolution
    def resolve(self, site: CallSite, caller: FunctionInfo) -> Optional[str]:
        """Best-effort name resolution: same class, then same file, then a unique match."""
        # `fh.read()` is not a call to a module-level function called `read`, and a
        # method on some other object cannot be resolved without type information.
        if site.is_attribute and not site.is_self_call:
            return None
        candidates = self.by_simple_name.get(site.callee_name, [])
        if not candidates:
            return None
        if site.is_self_call and caller.class_name:
            for cand in candidates:
                info = self.functions[cand]
                if info.class_name == caller.class_name and info.file == caller.file:
                    return cand
        same_file = [c for c in candidates if self.functions[c].file == caller.file]
        if len(same_file) == 1:
            return same_file[0]
        if len(candidates) == 1:
            return candidates[0]
        if same_file:
            return sorted(same_file)[0]
        return sorted(candidates)[0]

    # ------------------------------------------------------------------ query
    def callers_of(self, qualname: str) -> List[CallSite]:
        return self._callers.get(qualname, [])

    def call_sites_named(self, name: str) -> List[CallSite]:
        """Every call site whose callee is written as `name`, resolved or not.

        This is what finds the code left behind when a function is deleted: the
        function is gone from the tree, so there is nothing to resolve against.
        """
        return self._sites_by_name.get(name, [])

    def find(self, name: str) -> List[FunctionInfo]:
        """All functions whose simple name is `name`."""
        return [self.functions[q] for q in self.by_simple_name.get(name, [])]

    def functions_in(self, file: str) -> List[FunctionInfo]:
        return [f for f in self.functions.values() if f.file == file]

    def functions_touching(self, file: str, lines: Set[int]) -> List[FunctionInfo]:
        """Functions in `file` whose body contains at least one of `lines`."""
        return [f for f in self.functions_in(file)
                if any(f.lineno <= ln <= f.end_lineno for ln in lines)]

    def blast_radius(self, qualnames: Iterable[str], depth: int = 1) -> Dict[str, List[str]]:
        """Transitive set of callers, up to `depth` hops."""
        frontier = list(qualnames)
        seen: Set[str] = set()
        for _ in range(max(1, depth)):
            next_frontier: List[str] = []
            for name in frontier:
                for site in self.callers_of(name):
                    if site.caller and site.caller not in seen and site.caller not in qualnames:
                        seen.add(site.caller)
                        next_frontier.append(site.caller)
            frontier = next_frontier
            if not frontier:
                break
        return {name: sorted(s.caller for s in self.callers_of(name)) for name in qualnames}
