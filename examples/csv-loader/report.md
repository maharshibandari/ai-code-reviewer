# Code review report

Diff: `examples/csv-loader/change.diff`  
Reviewer: `offline-rules`  
Changed: 2 file(s), +6 / -6 lines

## Summary

5 finding(s).

| Severity | Count |
| --- | --- |
| critical | 2 |
| high | 1 |
| low | 2 |

| Category | Count |
| --- | --- |
| api | 3 |
| testing | 2 |

## Files changed

| File | Status | + | - |
| --- | --- | --- | --- |
| `loader/cli.py` | modified | 2 | 2 |
| `loader/reader.py` | modified | 4 | 4 |

## Blast radius

Functions changed by this diff, and the code that calls them.

- `load_records` is called from 1 place(s):
  - `loader/cli.py:11 (main)`
- `numeric_columns` is called from 1 place(s):
  - `loader/cli.py:13 (main)`

## Findings

### **critical** · api · `API003`

`loader/report.py:7` _(outside this diff)_  
`load_rows` was removed from loader/reader.py, but this code still calls it.

**Suggested fix:** Update this call site or restore the function.

### **critical** · api · `API003`

`loader/tests/test_reader.py:7` _(outside this diff)_  
`load_rows` was removed from loader/reader.py, but this code still calls it.

**Suggested fix:** Update this call site or restore the function.

### **high** · api · `API002`

`loader/cli.py:13` _(outside this diff)_  
`numeric_columns` now takes 2 required argument(s) (records, digits), but this call passes 1.

**Suggested fix:** Update this call site, or give the new parameter a default.

### low · testing · `TEST001`

`loader/reader.py:5`  
`load_records` is new or changed and no test in this tree calls it.

**Suggested fix:** Add a test that fails without this change.

### low · testing · `TEST001`

`loader/reader.py:10`  
`numeric_columns` is new or changed and no test in this tree calls it.

**Suggested fix:** Add a test that fails without this change.
