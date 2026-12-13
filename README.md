# ai-code-reviewer

Reviews a git diff and reports what a careful reviewer would flag: the problem, the
line, a severity, a category and a suggested fix, as Markdown and JSON.

It works in three layers, and the middle one is the point:

1. **Parse the diff** into files, hunks and lines with old and new line numbers.
2. **Build an AST call graph** of the tree, so a change knows its blast radius: which
   functions changed, who calls them, and whether those calls still fit.
3. **Review** with a pluggable model layer. The default is a deterministic offline
   rule engine that needs no key and no network.

The call graph is what makes this more than a grep. Rename a function and forget a
caller in another file, and this finds it, because it knows the call site exists.

[![CI](https://github.com/maharshibandari/ai-code-reviewer/actions/workflows/ci.yml/badge.svg)](https://github.com/maharshibandari/ai-code-reviewer/actions/workflows/ci.yml)

## Quickstart

```
git clone <this repo> && cd ai-code-reviewer
pip install -e ".[dev]"          # no runtime dependencies; pytest for the tests
python -m pytest -q              # 47 tests, about 1 second

python -m ai_code_reviewer review --diff examples/csv-loader/change.diff \
    --repo examples/csv-loader/after --out /tmp/report --format both
```

Nothing needs an API key. The `openai` reviewer is optional and off by default.

## How it works

### 1. The diff parser (`ai_code_reviewer/diff.py`)

Reads a `git diff` into `FileDiff` objects holding `Hunk`s of `Line`s. Every line keeps
both its old and its new line number, because a finding without the line a reader
should open in the *new* file is useless.

Hunk bodies are consumed by counting lines rather than by trusting prefixes. A removed
line can legitimately start with `--`, and a parser that treats every `---` as a file
header gets that wrong. `tests/test_diff.py` has a case for it.

### 2. The call graph (`ai_code_reviewer/callgraph.py`)

Walks every `.py` file in the tree with `ast`, records each function (qualified name,
file, line span, parameters, required parameters, whether it is a method) and every
call made inside it. Calls are resolved to definitions with three rules, in order:

- `self.foo()` resolves to a method of the same class in the same file;
- a plain `foo()` prefers a definition in the same file;
- otherwise a unique definition anywhere in the tree.

Anything else stays unresolved on purpose: `fh.read()` is not a call to a module-level
function called `read`, and guessing otherwise produces confident nonsense.

From that graph: `callers_of(name)` is the blast radius, `call_sites_named(name)` finds
the code left behind when a function is deleted (nothing to resolve against, so it
matches by the name written at the call site), and `site.fits(function)` answers
"could this call still work after the signature changed".

### 3. The reviewers (`ai_code_reviewer/reviewers/`)

`Reviewer` is a two-method interface (`name`, `review(context)`), so the offline engine
and a hosted model are interchangeable and the report renderer never learns which one
ran.

- **`OfflineReviewer`** (default, `offline-rules`): 19 rules over the added lines, the
  AST and the call graph. Deterministic: the same diff gives the same report, every
  time. No key, no network.
- **`OpenAICompatibleReviewer`** (`--reviewer openai`): posts the diff plus the call
  graph context to any OpenAI-compatible `/chat/completions` endpoint and parses JSON
  findings back into the same `Finding` objects. It reads its key from
  `AI_REVIEWER_API_KEY`, never from the repository, and raises a clear error when the
  key is missing instead of quietly doing nothing.

## Worked examples

Both examples ship as a before tree, an after tree, the diff between them, and the
report for that diff. Regenerate either with the command in the quickstart.

### Example 1: `examples/order-service/`

A change adds a retry wrapper around a card charge. It looks reasonable and it is
wrong in three ways. The committed report finds:

| Severity | Rule | Line | What it says |
| --- | --- | --- | --- |
| high | `SEC003` | 3 | `STRIPE_KEY` is a string literal in source |
| high | `BUG003` | 10 | `backoff=[]` is a shared mutable default |
| high | `BUG001` | 16 | bare `except:` hides the real failure |
| low | `MAINT001` | 18 | `print` in library code |

### Example 2: `examples/csv-loader/`

A rename: `load_rows` becomes `load_records`, and `numeric_columns` loses the default
on its second parameter. One caller was updated, two were not. This is the case a
line-by-line linter cannot see, and the call graph can:

| Severity | Rule | Where | What it says |
| --- | --- | --- | --- |
| critical | `API003` | `loader/report.py:6` | still calls `load_rows`, which no longer exists |
| critical | `API003` | `loader/tests/test_reader.py:1` | the test still imports the old name |
| high | `API002` | `loader/cli.py:13` | `numeric_columns` now needs 2 arguments, this call passes 1 |
| low | `TEST001` | `loader/reader.py:5` | `load_records` has no test |
| low | `TEST001` | `loader/reader.py:11` | `numeric_columns` has no test |

The report also lists the blast radius: `load_records` is called from
`loader/cli.py:11`, `numeric_columns` from `loader/cli.py:13`.

## Measured accuracy

The benchmark is 14 cases under `benchmarks/cases/`, each a before tree, an after tree,
a diff and a `labels.json` naming the planted issue (file, line, rule). `python -m
ai_code_reviewer benchmark --corpus benchmarks/cases` prints this:

## Overall

| Cases | Labelled issues | Found | Missed | False positives | Precision | Recall | F1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 14 | 16 | 16 | 0 | 0 | 1.00 | 1.00 | 1.00 |

## Per rule

| Rule | Labelled | Found |
| --- | --- | --- |
| `API002` | 1 | 1 |
| `API003` | 2 | 2 |
| `BUG001` | 1 | 1 |
| `BUG002` | 1 | 1 |
| `BUG003` | 1 | 1 |
| `BUG004` | 2 | 2 |
| `BUG005` | 1 | 1 |
| `BUG006` | 1 | 1 |
| `BUG007` | 1 | 1 |
| `BUG008` | 1 | 1 |
| `MAINT001` | 1 | 1 |
| `SEC001` | 1 | 1 |
| `SEC002` | 1 | 1 |
| `SEC003` | 1 | 1 |

## Per case

| Case | Labelled | Found | Missed | False positives |
| --- | --- | --- | --- | --- |
| 01-bare-except | 1 | 1 | 0 | 0 |
| 02-swallowed-except | 1 | 1 | 0 | 0 |
| 03-mutable-default | 1 | 1 | 0 | 0 |
| 04-eval-input | 1 | 1 | 0 | 0 |
| 05-shell-true | 1 | 1 | 0 | 0 |
| 06-hardcoded-secret | 1 | 1 | 0 | 0 |
| 07-arity-change | 1 | 1 | 0 | 0 |
| 08-removed-function | 2 | 2 | 0 | 0 |
| 09-return-in-finally | 1 | 1 | 0 | 0 |
| 10-clean-change | 0 | 0 | 0 | 0 |
| 11-mixed-signal | 2 | 2 | 0 | 0 |
| 12-identity-compare | 2 | 2 | 0 | 0 |
| 13-open-without-with | 1 | 1 | 0 | 0 |
| 14-inconsistent-return | 1 | 1 | 0 | 0 |

## What it missed

Nothing.

## False positives

None.

**Read that table honestly.** The corpus is 14 small cases that I wrote, and the rules
were written with them in view, so 1.00/1.00 measures whether the rules fire where
they are supposed to fire, not how they would do on your repository. It is a
regression suite with a score attached. The cases that matter most are
`10-clean-change` (a correct change that must produce nothing) and `11-mixed-signal`
(two real issues among decoy lines that must not fire), because those are the two that
punish a rule for being greedy.

What this cannot find, and does not pretend to:

- **Type errors.** There is no type inference. `API002` compares argument counts, not
  argument types.
- **Dataflow bugs.** "This variable is used before it is assigned on one path" needs a
  real analysis; nothing here tracks values.
- **Anything about behaviour.** A wrong comparison, an off-by-one, a wrong constant:
  the rules see syntax and the call graph, not intent.
- **Cross-language or generated code.** Python `ast` only.
- **Semantics of a rename.** `API003` catches a deleted function that is still called.
  It cannot tell you that the *new* function does something different.

Known false-positive pressure, from running it on real trees:

- `TEST001` fires for any new public function the test tree never calls. It is only
  enabled when the repository has tests at all, but on a repo with thin tests it will
  be noisy. It is a nudge, not a defect.
- `MAINT001` (print in library code) will flag a deliberate CLI. Files under
  `scripts/`, `setup.py`, `conftest.py` and `__main__`-style entry points are excluded,
  but the rule is a heuristic.
- `SEC003` flags a name like `API_TOKEN` holding a long literal. A fake token in a
  fixture is a false positive, and a token read from a config file that is itself
  committed is a miss.

## Rules

| Rule | Severity | Category | What it flags |
| --- | --- | --- | --- |
| `BUG001` | high | bug | bare `except:` |
| `BUG002` | medium | bug | `except ...: pass`, swallowing the error |
| `BUG003` | high | bug | mutable default argument |
| `BUG004` | low | maintainability | `== None` instead of `is None` |
| `BUG005` | medium | bug | returns a value on one path, None on another |
| `BUG006` | high | bug | `return` inside `finally` |
| `BUG007` | low | bug | `is` compared with a literal |
| `BUG008` | low | maintainability | `open()` without a context manager |
| `SEC001` | critical | security | `eval` / `exec` |
| `SEC002` | high | security | `subprocess(..., shell=True)` |
| `SEC003` | high | security | secret assigned as a string literal |
| `SEC004` | high | security | `os.system` |
| `SEC005` | high | security | `verify=False` on an HTTP call |
| `API001` | info | api | signature changed, callers exist |
| `API002` | high | api | call site no longer matches the signature |
| `API003` | critical | api | function deleted, still called |
| `TEST001` | low | testing | changed function no test calls |
| `MAINT001` | low | maintainability | `print` in library code |
| `MAINT002` | info | maintainability | new TODO/FIXME |

## The report

`--format both` writes `<prefix>.md` and `<prefix>.json`. The JSON is the machine
contract:

```json
{
  "meta": {"reviewer": "offline-rules", "diff": "change.diff", "files_changed": 1,
           "additions": 15, "deletions": 1, "files": [...]},
  "summary": {"total": 4, "by_severity": {"high": 3, "low": 1},
              "by_category": {"bug": 2, "security": 1, "maintainability": 1}},
  "findings": [{"file": "order_service/payments.py", "line": 3, "severity": "high",
                "category": "security", "rule": "SEC003", "message": "...",
                "suggestion": "...", "in_diff": true}],
  "blast_radius": {"charge_with_retry": ["order_service/payments.py:24 (charge)"]}
}
```

`in_diff` is false for findings that live outside the diff, such as a call site in
another file that the change broke. Those are the ones a per-file linter cannot report.

## In CI

```
python -m ai_code_reviewer review --diff pr.diff --repo . --out review --fail-on high
```

Exits 1 if anything at or above the threshold was found, 0 otherwise. The report is
written either way.

## Tests

```
python -m pytest -q
```

| File | What it proves |
| --- | --- |
| `tests/test_diff.py` | multi-file diffs, added and deleted files, renames, binary sections, both-side line numbers, a removed line that looks like a header |
| `tests/test_callgraph.py` | definitions, cross-file resolution, transitive blast radius, unresolved call-site index, arity bookkeeping, syntax errors recorded instead of raised |
| `tests/test_offline_reviewer.py` | every rule fires on a minimal change, clean code produces nothing, `API002`/`API003` point at the broken call site, findings are sorted by severity |
| `tests/test_report_and_benchmark.py` | JSON and Markdown shape, out-of-diff labelling, precision/recall arithmetic |
| `tests/test_providers.py` | the hosted reviewer refuses to run without a key, parses fenced JSON, skips malformed items |

CI runs the suite on Python 3.10 and 3.12, then reviews both worked examples and runs
the benchmark, so a rule that stops working fails the build.

## Layout

```
ai_code_reviewer/diff.py        unified diff parser
ai_code_reviewer/callgraph.py   AST call graph, resolution, blast radius
ai_code_reviewer/reviewers/     base interface, offline rules, hosted provider
ai_code_reviewer/report.py      Markdown and JSON rendering
ai_code_reviewer/benchmark.py   labelled-corpus scoring
ai_code_reviewer/cli.py         review, benchmark, graph
examples/                       two worked examples with committed reports
benchmarks/cases/               14 labelled cases
```

## Limitations

- Python only, and only code `ast` can parse.
- One file at a time for rule matching; the call graph is what gives it the rest of
  the tree.
- The offline rules are deliberately narrow. A wide rule with a low hit rate makes a
  reviewer that people turn off, which is worse than a reviewer that misses things.
- No incremental mode: it re-parses the tree on every run. Fine up to a few thousand
  files.

## Licence

MIT. See `LICENSE`.
