from ai_code_reviewer.diff import ADDED, CONTEXT, REMOVED, parse_diff

SIMPLE = """diff --git a/app.py b/app.py
index 111..222 100644
--- a/app.py
+++ b/app.py
@@ -1,3 +1,4 @@
 import os
-x = 1
+x = 2
+y = 3
 print(x)
"""


def test_parses_one_file_with_one_hunk():
    files = parse_diff(SIMPLE)
    assert len(files) == 1
    f = files[0]
    assert f.path == "app.py"
    assert f.status == "modified"
    assert len(f.hunks) == 1
    assert [ln.kind for ln in f.hunks[0].lines] == [CONTEXT, REMOVED, ADDED, ADDED, CONTEXT]


def test_line_numbers_are_tracked_on_both_sides():
    hunk = parse_diff(SIMPLE)[0].hunks[0]
    assert hunk.lines[0].old_lineno == 1 and hunk.lines[0].new_lineno == 1
    assert hunk.lines[1].old_lineno == 2 and hunk.lines[1].new_lineno is None
    assert hunk.lines[2].new_lineno == 2 and hunk.lines[2].old_lineno is None
    assert hunk.lines[3].new_lineno == 3
    assert hunk.lines[4].new_lineno == 4


def test_added_and_removed_accessors():
    f = parse_diff(SIMPLE)[0]
    assert dict(f.added_lines()) == {2: "x = 2", 3: "y = 3"}
    assert dict(f.removed_lines()) == {2: "x = 1"}
    assert f.stats() == (2, 1)


def test_added_file_has_no_old_path():
    text = """diff --git a/new.py b/new.py
new file mode 100644
--- /dev/null
+++ b/new.py
@@ -0,0 +1,2 @@
+import os
+print(1)
"""
    f = parse_diff(text)[0]
    assert f.status == "added"
    assert f.old_path is None
    assert f.path == "new.py"
    assert f.stats() == (2, 0)


def test_deleted_file_keeps_the_old_path():
    text = """diff --git a/old.py b/old.py
deleted file mode 100644
--- a/old.py
+++ /dev/null
@@ -1,1 +0,0 @@
-print(1)
"""
    f = parse_diff(text)[0]
    assert f.status == "deleted"
    assert f.new_path is None
    assert f.path == "old.py"
    assert f.stats() == (0, 1)


def test_a_removed_line_that_looks_like_a_header_is_not_a_header():
    """A removed line may itself start with '--', which naive parsers mistake for ---."""
    text = """diff --git a/q.py b/q.py
--- a/q.py
+++ b/q.py
@@ -1,2 +1,2 @@
--- old comment line
+-- new comment line
 keep
"""
    files = parse_diff(text)
    assert len(files) == 1
    removed = dict(files[0].removed_lines())
    assert removed == {1: "-- old comment line"}


def test_binary_and_rename_sections():
    text = """diff --git a/logo.png b/logo.png
Binary files a/logo.png and b/logo.png differ
diff --git a/old_name.py b/new_name.py
rename from old_name.py
rename to new_name.py
"""
    files = parse_diff(text)
    assert files[0].status == "binary"
    assert files[1].status == "renamed"
    assert files[1].path == "new_name.py"


def test_empty_diff_has_no_files():
    assert parse_diff("") == []


def test_test_files_are_recognised():
    text = """diff --git a/tests/test_x.py b/tests/test_x.py
--- a/tests/test_x.py
+++ b/tests/test_x.py
@@ -1 +1 @@
-a = 1
+a = 2
"""
    assert parse_diff(text)[0].is_test is True
