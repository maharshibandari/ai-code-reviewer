from ai_code_reviewer.callgraph import CallGraph
from tests.conftest import write_tree

TREE = {
    "pkg/core.py": '''def helper(value):
    return value.strip()


def run(value):
    return helper(value)


def unused(value):
    return value
''',
    "pkg/app.py": '''from pkg.core import run


def main():
    return run(" x ")


def wrapper():
    return main()
''',
    "tests/test_core.py": '''from pkg.core import helper


def test_helper():
    return helper(" a ")
''',
}


def test_finds_every_function(tmp_path):
    write_tree(tmp_path, TREE)
    graph = CallGraph.build(str(tmp_path))
    assert set(graph.functions) == {
        "helper", "run", "unused", "main", "wrapper", "test_helper"
    }
    assert graph.functions["run"].file == "pkg/core.py"


def test_callers_resolve_across_files(tmp_path):
    write_tree(tmp_path, TREE)
    graph = CallGraph.build(str(tmp_path))
    callers = graph.callers_of("run")
    assert [c.caller for c in callers] == ["main"]
    assert [c.caller for c in graph.callers_of("main")] == ["wrapper"]
    assert graph.callers_of("unused") == []


def test_blast_radius_walks_more_than_one_hop(tmp_path):
    write_tree(tmp_path, TREE)
    graph = CallGraph.build(str(tmp_path))
    radius = graph.blast_radius(["run"], depth=2)
    assert radius["run"] == ["main"]
    assert graph.callers_of("main")[0].caller == "wrapper"


def test_call_sites_are_indexed_by_name_even_when_unresolved(tmp_path):
    write_tree(tmp_path, TREE)
    graph = CallGraph.build(str(tmp_path))
    sites = graph.call_sites_named("helper")
    assert len(sites) == 2                       # one in core.run, one in the test
    assert graph.call_sites_named("nope") == []


def test_signature_arity_is_tracked(tmp_path):
    write_tree(tmp_path, {"m.py": '''def f(a, b, c=1):
    return a


def g():
    return f(1, 2)
'''})
    graph = CallGraph.build(str(tmp_path))
    func = graph.functions["f"]
    assert func.params == ["a", "b", "c"]
    assert func.required_params == 2
    site = graph.callers_of("f")[0]
    assert site.n_positional == 2 and site.fits(func) is True

    func.params = ["a", "b", "c", "d"]
    func.required_params = 3
    assert site.fits(func) is False


def test_syntax_errors_are_recorded_not_raised(tmp_path):
    write_tree(tmp_path, {"bad.py": "def broken(:\n"})
    graph = CallGraph.build(str(tmp_path))
    assert "bad.py" in graph.parse_errors


def test_functions_touching_lines(tmp_path):
    write_tree(tmp_path, TREE)
    graph = CallGraph.build(str(tmp_path))
    assert [f.qualname for f in graph.functions_touching("pkg/core.py", {6})] == ["run"]
