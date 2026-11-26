# Robustness Hardening Plan (v2)

## Overview

Make `tests/test_robustness.py` pass without editing those tests and without
breaking `tests/test_engine.py` or the regression totals in `data/decisions.csv`.

The five changes are purely defensive. None alters economic math for valid
inputs, so the 153-not-shipped count and SAR 79,592 regression total are
unaffected. `data/decisions.csv` is never touched.

**Files touched (in order):**
1. `src/engine.py`       — sub-tasks A, B, C, E
2. `src/consolidation.py`— sub-task B
3. `src/audit.py`        — sub-task D
4. `src/tools.py`        — sub-task D (agent-facing wrapper)
5. `tests/test_robustness.py` — created once; never edited afterward

`src/agent.py`, `src/api.py`, `app/dashboard.py`, and `data/decisions.csv`
are **not changed**.

---

## Callers of `confirm_dispatch` (full grep result)

| Caller | How it calls | Impact of D |
|---|---|---|
| `tests/test_engine.py:147` | `confirm_dispatch(rid, "operator1", path=p)` — rid from a valid SHIP record decision | ✅ passes `_read_log`, succeeds |
| `src/tools.py:60` | `_confirm(record_id, operator)` — no `path` arg, uses default LOG | Needs a `try/except ValueError` wrapper added in sub-task D |
| `src/agent.py:15` | Only references the name as a string in the `requires` field; never calls it directly | No change needed |
| `docs/AGENT_DESIGN.md:12` | Documentation only | No change needed |

---

## Sub-Task A — `validate_batch()` in `engine.py`

**Status:** `[ ] pending`

### Intent
Add a pure function `validate_batch(b)` called at the very top of `decide()`,
before the missing-input block, that catches values that are present but
physically impossible or numerically degenerate. Returns a list of
`"invalid <field>"` strings — explicitly distinct from `"missing input: <field>"` —
so tests can assert on the exact reason prefix.

### Fields validated and their rules

| Field | Rule |
|---|---|
| `weight_t` | Must be a finite float **and** > 0 (`math.isfinite` + `> 0`). NaN and negative both invalid. |
| `moisture_pct` | If not `None`: finite and in `[0, 100]`. |
| `contamination_pct` | Finite and in `[0, 100]`. (Always present; default 0.0.) |
| `fiber_length_cm` | If not `None`: finite and **>= 0** (negative = sensor fault). |
| `composition` values | If `composition` is not `None`: every value must be finite and **>= 0**. A dict containing a NaN or negative share is invalid. |

### Expected Outcomes
- `decide()` with `weight_t=float("nan")` → `HUMAN_REVIEW`, `out["reasons"]`
  contains `"invalid weight_t"`.
- `decide()` with `contamination_pct=-5` or `contamination_pct=110` →
  `HUMAN_REVIEW`, reason contains `"invalid contamination_pct"`.
- `decide()` with `moisture_pct=float("nan")` → `HUMAN_REVIEW`, reason contains
  `"invalid moisture_pct"`.
- `decide()` with `fiber_length_cm=-1.0` → `HUMAN_REVIEW`, reason contains
  `"invalid fiber_length_cm"`.
- `decide()` with a composition dict containing a NaN value → `HUMAN_REVIEW`,
  reason contains `"invalid composition"`.
- All existing `test_engine.py` tests pass: they never supply these bad values.

### Todo List
- [ ] Add `import math` at the top of `src/engine.py`.
- [ ] Write `validate_batch(b: Batch) -> list[str]` in `src/engine.py`:
  - Check `weight_t`: not finite or <= 0 → append `"invalid weight_t"`.
  - Check `moisture_pct`: if not None and (not finite or < 0 or > 100) → append
    `"invalid moisture_pct"`.
  - Check `contamination_pct`: not finite or < 0 or > 100 → append
    `"invalid contamination_pct"`.
  - Check `fiber_length_cm`: if not None and (not finite or < 0) → append
    `"invalid fiber_length_cm"`.
  - Check `composition` values: if composition is not None and any value is not
    finite or < 0 → append `"invalid composition"`.
- [ ] At the very start of `decide()` (before `miss = []`), call
  `validate_batch(b)`; if the list is non-empty, populate `out["reasons"]`
  with the list, set `out["outcome"] = REVIEW`, set `out["headline"]`, and
  `return out`.

### Relevant Context
- `Batch` dataclass: `engine.py:26-36`.
- Existing missing-input check starts at `engine.py:135`.
- `decide()` signature: `engine.py:127`.

---

## Sub-Task B — Multi-trip charge in `_value()` and `consolidation.py`

**Status:** `[ ] pending`

### Intent
When a single batch weight exceeds `truck_capacity_t`, it fills more than one
truck. The fixed trip charge must scale by `ceil(weight / truck_capacity_t)`.
The same applies to the consolidated pool weight.

### Expected Outcomes
- `weight_t=25`, `truck_capacity_t=20`, `trip_sar=400` → `trips=2`,
  `trip_total=800`, `batch_net = 25 * per_t - 800`.
- With `trip_sar=0.0` (default): `ceil(anything) * 0 == 0` — identical to
  current behaviour; regression total unchanged.
- Pool net with `total_weight_t=35` and `truck_capacity_t=20` uses `ceil=2`.
- Existing consolidation test pool weight ≤ 20 t → `ceil=1` → result unchanged.

### Todo List
- [ ] In `src/engine.py`, `_value()` function (`line 47`):
  - Compute `trips = math.ceil(w / cfg.truck_capacity_t) if cfg.truck_capacity_t > 0 else 1`.
  - Replace both `cfg.trip_sar` occurrences in the return dict with
    `trips * cfg.trip_sar`; keep the key name `trip_total`.
  - `batch_net = w * per_t - trips * cfg.trip_sar`.
- [ ] In `src/consolidation.py` (`line 34`):
  - Add `import math` at the top.
  - Replace `cfg.trip_sar` with
    `math.ceil(tw / cfg.truck_capacity_t) * cfg.trip_sar`.

### Relevant Context
- `_value()`: `engine.py:47-57`.
- Pool net: `consolidation.py:34`.
- `truck_capacity_t` default: 20.0 (`config.py:14`).
- `trip_sar` default: 0.0 (`config.json:6`).

---

## Sub-Task C — Named contamination rejection reason

**Status:** `[ ] pending`

### Intent
When contamination is the **proximate cause** of a suitability failure —
i.e., the uncontaminated suitability score would have cleared the gate but
the contamination multiplier pulls it below — the rejection reason must be
`"high_contamination"` with a `detail` string containing the word
`"contamination"`. This is distinct from `"low_suitability"` (composition
quality alone is poor) and from the existing review flag for
`contamination_pct > cfg.max_contamination_pct` (which remains untouched).

### Expected Outcomes
- Batch with `contamination_pct=90` and passing composition →
  rejection `reason == "high_contamination"`, `detail` contains
  `"contamination"`.
- Batch whose composition suitability is intrinsically low (< `min_suitability`
  even with zero contamination) → rejection `reason == "low_suitability"` as
  before.
- Existing review flag in `decide()` for `contamination_pct > max_contamination_pct`
  is not changed.

### Todo List
- [ ] In `evaluate_options()` (`engine.py:85-88`), after computing `suit`:
  - Compute `suit_no_contam = sum(comp.get(c, 0) / 100 * q[f"suit_{c}"] for c in COMP)` (the suitability score without the contamination multiplier).
  - In the `if reason is None and suit < cfg.min_suitability` block, check:
    - If `suit_no_contam >= cfg.min_suitability`: set
      `reason = "high_contamination"`,
      `detail = f"contamination {b.contamination_pct:.1f}% reduces suitability to {suit:.2f} below gate {cfg.min_suitability:g}"`.
    - Else: keep existing `reason = "low_suitability"` path.
- [ ] No changes to the review-flag block in `decide()` (`engine.py:181`).

### Relevant Context
- Suitability line: `engine.py:85`.
- Suitability gate check: `engine.py:86-87`.
- Contamination review flag: `engine.py:181`.

---

## Sub-Task D — `confirm_dispatch` raises on invalid record or non-SHIP outcome

**Status:** `[ ] pending`

### Intent
`audit.confirm_dispatch()` must validate the `record_id` before writing.
On failure it **raises `ValueError`** (not returns an error dict) so
`pytest.raises(Exception)` in `test_robustness.py` catches it. The agent-facing
`tools.confirm_dispatch` wraps the call in a `try/except ValueError` and
returns `{"error": "..."}` for the agent, keeping the agent safe.

### Expected Outcomes
- `audit.confirm_dispatch("unknown-id", "op")` → raises `ValueError`.
- `audit.confirm_dispatch(rid, "op")` where `rid` points to a `HUMAN_REVIEW`
  record → raises `ValueError`.
- `audit.confirm_dispatch(rid, "op", path=p)` where `rid` is a valid SHIP
  record in log at `p` → appends and returns `{"dispatched": False, ...}` as
  now.
- `tools.confirm_dispatch("unknown-id", "op")` → returns
  `{"error": "unknown_record", "record_id": "unknown-id"}` without raising.
- Existing `test_audit_confirmation_does_not_dispatch`:
  - Uses `path=p` (tmp_path log); `rid` is a just-written SHIP decision.
  - Calls `audit.confirm_dispatch(rid, "operator1", path=p)`.
  - Still returns `{"dispatched": False, ...}`, log has 2 lines. ✅

### Todo List
- [ ] Add `_read_log(path) -> dict` helper in `src/audit.py`:
  - Opens the log file at `path` (or `LOG` if `None`) if it exists.
  - Returns a dict `{record_id: decision_record}` for all lines where
    `event == "decision"`.
  - Returns `{}` if the file does not exist.
- [ ] At the top of `confirm_dispatch()` in `src/audit.py` (before `_append`):
  - Call `records = _read_log(path)`.
  - If `record_id` not in `records` → `raise ValueError(f"unknown record_id {record_id!r}")`.
  - If `records[record_id]["outcome"] != SHIP` → `raise ValueError(f"record {record_id!r} has outcome {records[record_id]['outcome']!r}, not SHIP")`.
  - Import `SHIP` constant from `engine.py` **or** use the string literal
    `"SHIP"` to avoid a circular import (audit ← engine is fine; engine already
    imports from audit via tools, so check import graph before using the
    constant).
- [ ] In `src/tools.py`, wrap the `_confirm` call:
  ```
  def confirm_dispatch(record_id: str, operator: str) -> dict:
      try:
          return _confirm(record_id, operator)
      except ValueError as e:
          return {"error": str(e), "record_id": record_id}
  ```
  The `path` kwarg is not exposed through `tools.confirm_dispatch` (agent
  callers always use the production log).

### Circular-import note
`src/audit.py` does not currently import from `src/engine.py`. Importing `SHIP`
from `engine.py` in `audit.py` would create a cycle
(`engine → consolidation → engine` is already managed; `audit` is a leaf).
Check whether `src/engine.py` imports `src/audit.py`. It does **not** directly
(only `tools.py` imports both). Using the string literal `"SHIP"` in `audit.py`
is therefore safe and simpler.

### Relevant Context
- `confirm_dispatch` in `audit.py:29-34`.
- `tools.py` passthrough: `tools.py:59-60`.
- `agent.py` only references the name as a string — no call to wrap.
- `test_engine.py:147` calls `audit.confirm_dispatch` directly with `path=p`.

---

## Sub-Task E — `unusable_image` path in `decide()`

**Status:** `[ ] pending`

### Intent
`"unusable_image"` is a valid output class of the classifier
(`classifier.py:7`). When it is the `dominant_class` and no verified
`composition` is provided, `decide()` must not build a fake 60% assumed
composition and proceed to route. It must return `HUMAN_REVIEW` with a
`clarification` asking for a new photo. The clarification string must contain
the word `"photo"` or `"image"` so the test can assert it.

### Expected Outcomes
- `Batch(dominant_class="unusable_image", composition=None, ...)` →
  `HUMAN_REVIEW`, `"composition"` in `missing_inputs`,
  `"photo"` or `"image"` in `clarification`.
- `Batch(dominant_class="leaflet", ...)` → still enters screening path,
  no change.
- `Batch(composition={...}, dominant_class="unusable_image", ...)` → has a
  verified composition; the guard is irrelevant; routing proceeds normally.

### Todo List
- [ ] In `decide()` at the composition-fallback block (`engine.py:140-143`):
  - Before `comp = {c: 0.0 ...}`, add:
    ```
    if b.dominant_class == "unusable_image":
        miss.append("composition")
    else:
        # existing: build assumed comp
    ```
  - Extend the `ask` dict in the missing-input block (`engine.py:149`) with an
    entry for the `"composition"` key that checks `b.dominant_class == "unusable_image"`:
    ```
    "composition": (
        "The photo could not be classified. Please retake and upload a clearer image."
        if b.dominant_class == "unusable_image"
        else "I need either a verified composition (%) or at least the dominant residue class from the photo."
    ),
    ```

### Relevant Context
- Dominant-class fallback block: `engine.py:140-143`.
- `ask` dict: `engine.py:149-151`.
- `CLASSES` in `classifier.py:7` includes `"unusable_image"`.

---

## Regression Safety Analysis

| Change | Effect on `decisions.csv` rows | Effect on SAR total |
|---|---|---|
| A — validate_batch | Rejects NaN/negative/out-of-range; none present in `batches.csv` (data.py already enforces bounds on load) | None |
| B — multi-trip | `trip_sar=0` in `config.json`; `0 × ceil(anything) = 0` | None |
| C — contamination reason | Changes only the rejection reason string; routing decision is identical | None |
| D — confirm_dispatch | Audit layer only; no routing logic changed | None |
| E — unusable_image | No batch in `batches.csv` has `dominant_class="unusable_image"`; that field is not in the CSV at all | None |

---

## Existing Tests That Need Attention (but not editing)

| Test | Potential interaction | Expected status |
|---|---|---|
| `test_regression_against_reference` | A, B, C, E never fire on CSV data | ✅ unaffected |
| `test_153_not_shipped` | Same | ✅ unaffected |
| `test_audit_confirmation_does_not_dispatch` | D — uses `path=p`, valid SHIP record | ✅ unaffected |
| `test_consolidation_needs_trip_charge_and_compatible_batches` | B — pool weight ≤ 20 t, `ceil=1` | ✅ unaffected |
| `test_transport_cost_is_configurable_and_changes_result` | B — `trip_sar=0` in that test | ✅ unaffected |
| `test_dominant_class_only_is_screening_review` | E — uses `"leaflet"`, not `"unusable_image"` | ✅ unaffected |
| `test_wet_constructed_batch_rejected_for_biochar` | C — reason checked is `"moisture_too_high"`, not suitability | ✅ unaffected |
