# Code review report

Diff: `examples/order-service/change.diff`  
Reviewer: `offline-rules`  
Changed: 1 file(s), +15 / -1 lines

## Summary

4 finding(s).

| Severity | Count |
| --- | --- |
| high | 3 |
| low | 1 |

| Category | Count |
| --- | --- |
| bug | 2 |
| maintainability | 1 |
| security | 1 |

## Files changed

| File | Status | + | - |
| --- | --- | --- | --- |
| `order_service/payments.py` | modified | 15 | 1 |

## Findings

### **high** · security · `SEC003`

`order_service/payments.py:3`  
`STRIPE_KEY` is assigned a string literal in source. Secrets in the repository end up in history, forks and clones.

**Suggested fix:** Read it from the environment or a secret store, and rotate the value if this was ever pushed.

### **high** · bug · `BUG003`

`order_service/payments.py:10`  
Default argument `[]` in `charge_with_retry` is created once and shared by every call, so mutations leak between calls.

**Suggested fix:** Default to None and build the container inside the function.

### **high** · bug · `BUG001`

`order_service/payments.py:16`  
Bare `except:` catches everything, including KeyboardInterrupt and SystemExit, and hides the real error type.

**Suggested fix:** Catch the specific exception you expect, e.g. `except ValueError:`.

### low · maintainability · `MAINT001`

`order_service/payments.py:18`  
`print` in library code cannot be filtered or redirected by the caller.

**Suggested fix:** Use the `logging` module at the right level.
