---
name: palm-decision-review
description: Use when reviewing any code change to the PalmRoute project — walks through hard-coded prices/yields/costs, regression against data/decisions.csv, missing tests, and dispatch paths that bypass operator confirmation or accept LLM-supplied operator names.
---

# PalmRoute Decision Review

Activate whenever a code change touches `src/`, `tests/`, `config.json`, `data/`, or `app/` in the PalmRoute workspace. Work through the four gates below in order. Report each finding with the file path and line number. Only flag real issues — do not raise hypothetical ones.

---

## Gate 1 — Hard-coded prices, yields, and costs in Python

**Rule:** Every economic number must come from `config.json` (via `src/config.py::Config`) or from a CSV row (via `src/data.py`). No SAR amount, yield fraction, transport rate, or processing cost may be a Python literal in `src/` or `app/`.

**How to check:**

1. For every changed `.py` file in `src/` and `app/`, grep for bare numeric literals that look financial:
   - Patterns to flag: `= \d+\.?\d*\s*(#.*SAR|#.*sar|#.*yield|#.*cost|#.*price|#.*rate|#.*per_t)` and any float/int assigned to a name containing `sar`, `price`, `yield`, `cost`, `rate`, `transport`, `loading`, `trip`, `margin`, `revenue`, or `processing`.
   - Use `grep` on each changed file with the pattern `(sar|price|yield|cost|rate|transport|loading|trip|margin|revenue|processing)\s*=\s*[0-9]` (case-insensitive).

2. Known acceptable numeric literals (do NOT flag these):
   - `0`, `0.0`, `100`, `1` used as identity values (zero contamination default, 100% scale, loop indices).
   - `src/config.py` itself — it holds the dataclass defaults, which are explicitly labelled `# ASSUMPTION`.
   - `tests/` — test files may construct `Config.replace(transport_sar_per_t_km=0.1)` for scenario tests.

3. If a flagged literal is in `src/engine.py`, `src/tools.py`, `src/consolidation.py`, or `app/`, it is a **blocker**: the number must be moved to `config.json` and read through `Config` before the change merges.

4. Report format: `HARD-CODED VALUE: <file>:<line> — '<code snippet>' (suggest moving to config.json key <suggested_key>)`.

---

## Gate 2 — Regression against `data/decisions.csv`

**Rule:** The engine must continue to produce exactly 153 `leave_or_local_use` decisions and a total net of **79 592 SAR** across all 300 batches in `data/batches.csv`, matching `data/decisions.csv` column for column.

**How to check:**

1. If the change touches `src/engine.py`, `src/config.py`, `src/data.py`, `src/consolidation.py`, or `config.json`, the regression must be re-verified.

2. Run:
   ```
   pytest PalmRoute/tests/test_engine.py::test_regression_against_reference PalmRoute/tests/test_engine.py::test_153_not_shipped -v
   ```
   from the workspace root. Both tests must pass.

3. If either test fails, identify which column broke (`strict_decision`, `strict_plant`, or `strict_net`) for which `batch_id`, and report it as a **blocker**.

4. If `data/decisions.csv` itself was edited, verify that the new values are self-consistent: `net_value_sar` must equal the engine's `strict_net` for each row under the new `config.json`. Use `grep` to check that no row has a non-zero `net_value_sar` where `decision` is `leave_or_local_use` (those should always be `0.0`).

5. If the change adds or removes columns from `data/decisions.csv`, confirm that `test_regression_against_reference` in `tests/test_engine.py` still reads the correct columns (`decision`, `plant_id`, `net_value_sar`).

6. Report format: `REGRESSION BREAK: <test_name> failed for batch <batch_id> — expected <expected> got <actual>`.

---

## Gate 3 — Missing tests

**Rule:** Every new public function or method added to `src/` must have at least one test. Every new guardrail or policy path in `src/llm_agent.py` must have a dedicated unit test.

**How to check:**

1. List every new function or class added in `src/` by the change. For each one, search `tests/` for its name:
   ```
   grep -r "<function_name>" PalmRoute/tests/
   ```
   If no match exists, that is a **missing test**.

2. For changes to `src/engine.py::decide()` that introduce a new outcome branch or flag: confirm a test exercises that exact branch. Check `tests/test_engine.py` and `tests/test_robustness.py`.

3. For changes to `src/llm_agent.py`:
   - Any new guard in `_dispatch_tool` → needs a test in `tests/test_llm_agent.py`.
   - Any change to the `SYSTEM_PROMPT` constant → needs a test verifying the new clause is honoured by the stub (or a note that it must be verified against a live LLM).
   - Any new tool added to `TOOL_SCHEMAS` → needs at least one conversation test.

4. For changes to `src/tools.py` or `src/audit.py` → confirm `tests/test_engine.py` or `tests/test_robustness.py` cover the new code path.

5. Run the full test suite to confirm no existing test was broken:
   ```
   pytest PalmRoute/tests/ -q
   ```
   Report any new failures as **blockers**.

6. Report format: `MISSING TEST: <src/file.py>::<function_name> — no test found in tests/`.

---

## Gate 4 — Dispatch paths that bypass operator confirmation

This gate has two sub-checks: **A** (code paths that call `confirm_dispatch` without a session-injected operator) and **B** (paths that accept or forward an LLM-supplied operator name).

### 4-A: Unguarded dispatch calls

**Rule:** `confirm_dispatch` (in `src/audit.py` and `src/tools.py`) must only be called after the following three conditions have all been satisfied at call time:

1. `self._operator` is non-empty (the session operator was set before the conversation began).
2. The `record_id` is in `self._session_record_ids` (it was produced by `decide_batch` in this session).
3. Any LLM-supplied `"operator"` argument has been stripped before the call.

**How to check:**

1. Search for every call site of `confirm_dispatch` across the changed files:
   ```
   grep -rn "confirm_dispatch" PalmRoute/src/ PalmRoute/app/ PalmRoute/wxo/
   ```

2. For each call site outside `src/llm_agent.py::_dispatch_tool`, verify that the three conditions above are enforced by the caller or a wrapper. If a call site passes `operator` from a user-supplied string, a request body, or an LLM tool-call argument directly, it is a **blocker**.

3. In `src/llm_agent.py::_dispatch_tool`, confirm the three guard lines are still present and in order:
   - `args = {k: v for k, v in arguments.items() if k != "operator"}` — strips LLM-supplied operator.
   - `if not self._operator or not self._operator.strip(): return {"error": "operator name is required — not set in session"}` — rejects empty session operator.
   - `if rid not in self._session_record_ids: return {"error": "record_id not from this session"}` — rejects out-of-session record IDs.
   If any of these three lines is missing or reordered, it is a **blocker**.

4. Check `app/dashboard.py` and any new API endpoint in `src/api.py`: operator identity must come from the application session (e.g. a login token, a session variable), not from a form field, URL parameter, or JSON body that the operator typed.

5. Report format: `UNGUARDED DISPATCH: <file>:<line> — confirm_dispatch called without <which guard> check`.

### 4-B: LLM-supplied operator names

**Rule:** The `"operator"` key must never travel from an LLM tool-call argument to an actual `confirm_dispatch` call. The session operator in `self._operator` is the only valid source.

**How to check:**

1. In `TOOL_SCHEMAS` for `confirm_dispatch` (in `src/llm_agent.py`), confirm `"operator"` is **absent** from `"properties"`. If it appears, the LLM can supply it and a jailbreak could inject an arbitrary operator name — **blocker**.

2. Search for any code that reads `arguments["operator"]` or `args.get("operator")` and passes it into a `confirm_dispatch` call without first checking that the value equals `self._operator`:
   ```
   grep -n '"operator"' PalmRoute/src/llm_agent.py
   ```
   The only acceptable line is the one that **strips** it: `{k: v for k, v in arguments.items() if k != "operator"}`.

3. In `tests/`, confirm that at least one test asserts the following **behaviour**: when `_dispatch_tool` receives `{"record_id": "...", "operator": "admin"}` for a session configured with `operator="sara"`, the underlying `confirm_dispatch` is called with `operator="sara"` (not `"admin"`), and no error is returned. The test may live in any file; check by behaviour, not by test name.

4. If the change adds a new tool to `TOOL_SCHEMAS` that accepts any kind of identity or authorization argument, flag it for explicit review: identity arguments in LLM-visible schemas are a prompt-injection risk.

5. Report format: `LLM OPERATOR INJECTION RISK: <file>:<line> — operator argument visible to LLM or not stripped before dispatch`.

---

## Summary Report

After all four gates, produce a summary in this format:

```
## PalmRoute Decision Review — Summary

**Gate 1 (Hard-coded values):** PASS | <N> blocker(s)
**Gate 2 (Regression):**        PASS | <N> blocker(s)
**Gate 3 (Missing tests):**     PASS | <N> blocker(s)
**Gate 4-A (Unguarded dispatch):** PASS | <N> blocker(s)
**Gate 4-B (LLM operator injection):** PASS | <N> blocker(s)

**Overall:** APPROVE / REQUEST CHANGES

Blockers:
- [list each blocker with file:line and a one-sentence fix]
```

A change is **APPROVE** only when all five sub-results are PASS. Any blocker is **REQUEST CHANGES**.
