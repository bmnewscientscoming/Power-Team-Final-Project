# Classifier Confidence & Model-Fallback Plan

## Overview

`src/classifier.py` currently has a fixed stub: `confidence=1.0`, `image_quality="ok"`, and no
real-model path. `decide()` already handles `dominant_class="unusable_image"` and the
`composition_source="dominant_only"` screening path, but it ignores the `confidence` and
`image_quality` values that `predict_components()` returns, and the engine has no path that
promotes a *low-confidence* or *mixed-class* prediction to `HUMAN_REVIEW`.

This plan adds four things, in order:

1. **Sub-task A** — make `predict_components()` return meaningful `confidence` and `image_quality`
   values in simulation mode, and add a real-model load path (`models/palm_cnn.pt`).
2. **Sub-task B** — add a `classify_image()` tool in `src/tools.py` that is the agent-facing
   wrapper (thin, JSON-in/JSON-out).
3. **Sub-task C** — make `decide()` consume `confidence` and `image_quality` from the batch
   (passed as new optional `Batch` fields) and promote to `HUMAN_REVIEW` when below
   `cfg.classifier_min_confidence` or when `dominant_class == "mixed"`.
4. **Sub-task D** — write `tests/test_classifier.py` covering all four listed scenarios.

**Files touched (in order):**
1. `src/classifier.py` — sub-tasks A
2. `src/engine.py` — sub-task C (`Batch` dataclass + `decide()`)
3. `src/tools.py` — sub-task B
4. `tests/test_classifier.py` — sub-task D (new file)

**Files NOT touched:**
`data/decisions.csv`, `tests/test_engine.py`, `tests/test_robustness.py`, `src/audit.py`,
`src/consolidation.py`, `src/api.py`, `src/agent.py`.

**Regression safety:** The two new `Batch` fields default to `None`. All existing test batches
are constructed without them, so `decide()` behaviour for existing tests is unchanged.
`classifier_min_confidence` already exists in `Config` (default 0.7) and `config.json` (0.7),
so no config change is needed.

---

## Sub-Task A — `predict_components()` confidence, image_quality, and model-fallback

**Status:** `[x] done`

### Intent

The stub must do two things it does not do now:

1. **Simulation path** (no `models/palm_cnn.pt`): return a `confidence` that reflects the
   simulated dominant share (e.g. the actual top-component percentage / 100, capped at 1.0),
   set `image_quality` to `"ok"` (the CSV data is clean), and label `source` as
   `"csv_lookup_simulation"`.  The `source` value already says "simulation" — that is the
   visible label the user asked for.

2. **Real-model path** (`models/palm_cnn.pt` present): load the model once at import time using
   a lazy loader, run inference on the supplied `image` bytes/array, and return the same dict
   shape. If the model file is absent, fall through to simulation without raising. If a real
   image is passed but no model is present, raise `NotImplementedError` (same behaviour as now,
   but with a clearer message).

The return dict shape is **unchanged** from the existing docstring:
```
{
  composition_pct: dict[str, float],   # pct per COMP key
  dominant_class: str,                 # one of CLASSES
  confidence: float,                   # 0.0–1.0
  image_quality: str,                  # "ok" | "blurry" | "dark" | "not_flat"
  fiber_length_cm_estimate: float,
  source: str                          # "csv_lookup_simulation" | "palm_cnn_v1" | ...
}
```

`image_quality != "ok"` → caller should set `dominant_class = "unusable_image"`. The
classifier itself does not set `dominant_class = "unusable_image"` for image-quality
failures — it sets `image_quality` and lets the caller decide, so the stub and real paths
remain symmetric.

### Expected Outcomes

- `predict_components(batch_id="B0008")` returns `source == "csv_lookup_simulation"` and
  `confidence` between 0 and 1 (not always 1.0).
- `predict_components(batch_id="B0008")` where the dominant pct is, say, 65% →
  `confidence == 0.65` (or similar derivation; exact formula stated in todo).
- With a file at `models/palm_cnn.pt` present, calling with `image=<bytes>` does not fall
  through to the CSV path.
- With `models/palm_cnn.pt` absent and `image=<bytes>` and no `batch_id` → raises
  `NotImplementedError` with a message containing `"simulation"`.
- Existing calls `predict_components(batch_id=...)` continue to work with no change to
  callers.

### Todo List

- [ ] In `src/classifier.py`, compute `confidence` in simulation mode as
  `round(max(comp.values()) / 100, 4)` (the dominant component's percentage, normalised to
  0–1). This gives a low score for genuinely mixed batches and a high score for clean ones,
  with no new magic numbers in Python.
- [ ] Set `dom = "mixed"` when `comp[top] < 50` (already done) — also set
  `confidence = round(comp[top] / 100, 4)` in that branch to make it explicit.
- [ ] Add a `_load_model()` function that checks `ROOT / "models" / "palm_cnn.pt"` and
  returns the loaded model or `None`. Load once (module-level lazy singleton `_model`).
  Use `importlib` to try `import torch` only inside this function so the module stays
  importable when PyTorch is not installed.
- [ ] At the top of `predict_components()`: if `image is not None` and `_model is not None`,
  run the real model branch (placeholder body: `raise NotImplementedError("real model
  inference not yet implemented")` — to be filled when training is done). If `image is not
  None` and `_model is None`, raise `NotImplementedError` with message
  `"No trained model at models/palm_cnn.pt. Use batch_id for simulation."`.
- [ ] The stub path (`batch_id` lookup) is unchanged except for the confidence derivation
  above.

### Relevant Context

- `CLASSES`: `classifier.py:7` — `["whole_frond", "rachis", "leaflet", "fiber", "seed_kernel", "mixed", "unusable_image"]`
- `_MAP`: `classifier.py:8` — maps COMP keys to CLASSES names
- `ROOT`: `config.py:6` — project root, used to form `models/palm_cnn.pt` path
- Existing confidence default is `1.0` (`classifier.py:25`)
- `classifier_min_confidence` default: `0.7` (`config.py:23`)

---

## Sub-Task B — `classify_image()` tool in `src/tools.py`

**Status:** `[x] done`

### Intent

Add a thin agent-facing wrapper `classify_image(batch_id: str) -> dict` to `src/tools.py`
that calls `predict_components(batch_id=batch_id)` and returns the full result dict. This
keeps the classifier behind the same JSON-in/JSON-out tool boundary as the rest of the agent
tools, and means the agent can call classify first and then pass `dominant_class` and
`confidence` into `decide_batch`.

No `image` bytes are exposed through the tool interface (the agent workflow is text-based).

Also add `"classify_image"` to the `TOOL_SPECS` list.

### Expected Outcomes

- `tools.classify_image("B0008")` returns the same dict as
  `predict_components(batch_id="B0008")`.
- `TOOL_SPECS` contains an entry `name="classify_image"`.

### Todo List

- [ ] Add `from .classifier import predict_components as _predict` import in `src/tools.py`.
- [ ] Add function `classify_image(batch_id: str) -> dict` that returns
  `_predict(batch_id=batch_id)`.
- [ ] Append `dict(name="classify_image", description="...")` to `TOOL_SPECS`.

### Relevant Context

- `tools.py` imports pattern: `from .audit import ... as _confirm` (lines 3–6) — same aliasing
  pattern to follow.
- `TOOL_SPECS` list: `tools.py:63–70`.

---

## Sub-Task C — `decide()` consumes `confidence` and `image_quality`

**Status:** `[x] done`

### Intent

`decide()` currently only uses `dominant_class` from whatever the caller puts in `Batch`.
It needs two new optional fields — `classifier_confidence` and `image_quality` — so that a
caller who runs `predict_components()` and then builds a `Batch` can carry the classifier
metadata through to the routing decision.

The routing rules, in priority order (applied inside the existing missing-input / screening
block):

| Condition | Action |
|---|---|
| `dominant_class == "unusable_image"` | already handled: `miss.append("composition")`, clarification asks for new photo |
| `image_quality not in (None, "ok")` | treat as `unusable_image`: `miss.append("composition")`, clarification asks for new photo; set `dominant_class` to `"unusable_image"` internally for the ask-dict lookup |
| `dominant_class == "mixed"` | `miss.append("composition")`, clarification: "Photo class is mixed — verify composition directly." |
| `classifier_confidence` is not None and `< cfg.classifier_min_confidence` | flag as HUMAN_REVIEW with `review_reason`: "classifier confidence {conf:.0%} < threshold {threshold:.0%} — verify composition before dispatch"; this is a *review flag*, not a missing-input (composition is still used for a screening estimate) |

The confidence flag is a **review flag** (goes into `review_reasons` and sets
`provisional_outcome`), not a hard missing-input, because the composition estimate may still
be directionally useful for a screening recommendation. `mixed` and bad image quality are
hard missing-inputs because there is no usable dominant class at all.

### Expected Outcomes

- `Batch(..., dominant_class="mixed", ...)` → `HUMAN_REVIEW`, `"composition"` in
  `missing_inputs`, clarification contains `"mixed"`.
- `Batch(..., image_quality="blurry", ...)` → `HUMAN_REVIEW`, same path as `unusable_image`.
- `Batch(..., dominant_class="leaflet", classifier_confidence=0.4, ...)` → engine runs the
  screening estimate, but outcome is `HUMAN_REVIEW` with `review_reason` mentioning
  `"confidence"`.
- `Batch(..., dominant_class="leaflet", classifier_confidence=0.9, ...)` → screening path
  proceeds normally (review only if other flags fire).
- All existing `test_engine.py` tests pass: they construct `Batch` without
  `classifier_confidence` or `image_quality`, so both default to `None` and are ignored.

### Todo List

- [ ] Add two optional fields to the `Batch` dataclass in `src/engine.py`:
  ```
  classifier_confidence: Optional[float] = None
  image_quality: Optional[str] = None
  ```
- [ ] In `decide()`, after the `dominant_class == "unusable_image"` check and before the
  `else: screening = True` branch, add:
  - If `b.image_quality is not None and b.image_quality != "ok"`: treat identically to
    `unusable_image` — `miss.append("composition")` and ensure the ask-dict path for
    `"composition"` returns the photo-retake message.
  - If `b.dominant_class == "mixed"`: `miss.append("composition")` with clarification
    `"Photo class is mixed — verify composition directly."` (add `"mixed"` key to `ask` dict).
- [ ] In `decide()`, after the `miss` block returns (i.e., in the `flags` section), add:
  ```
  if b.classifier_confidence is not None and b.classifier_confidence < cfg.classifier_min_confidence:
      flags.append(f"classifier confidence {b.classifier_confidence:.0%} < threshold
          {cfg.classifier_min_confidence:.0%} - verify composition before dispatch")
  ```
  This flag integrates naturally with the existing `if flags and review:` block that
  promotes to `HUMAN_REVIEW`.

### Relevant Context

- `Batch` dataclass: `engine.py:26–37` — `classifier_confidence` and `image_quality` added
  as the last two optional fields.
- Existing `unusable_image` guard: `engine.py:171–172` — the `image_quality` guard goes
  alongside this.
- `ask` dict: `engine.py:182–188` — add `"mixed"` key.
- Flags section: `engine.py:192–196` — confidence flag appended here.
- `cfg.classifier_min_confidence`: `config.py:23`, default `0.7`.

---

## Sub-Task D — `tests/test_classifier.py`

**Status:** `[x] done`

### Intent

New test file covering four specified scenarios. All tests use only the stub (no real model
file needed to pass); the model-load path is tested by presence/absence of a temporary file.

### Tests to write

| Test name | What it tests |
|---|---|
| `test_simulation_confidence_reflects_dominant_share` | `predict_components(batch_id="B0008")` → `0 < confidence <= 1`, `source` contains `"simulation"` |
| `test_mixed_class_gives_low_confidence` | pick a batch where top pct < 50 (or construct one) → `dominant_class == "mixed"`, `confidence < 0.5` |
| `test_unusable_image_routes_to_review` | `Batch(dominant_class="unusable_image", ...)` passed to `decide()` → `outcome == HUMAN_REVIEW`, `"photo"` in clarification (already covered by `test_robustness.py` but duplicated here for clarity) |
| `test_low_confidence_routes_to_review` | `Batch(dominant_class="leaflet", classifier_confidence=0.3, moisture_pct=35, ...)` → `decide()` → `outcome == HUMAN_REVIEW`, `"confidence"` in `" ".join(review_reasons)` |
| `test_high_confidence_does_not_flag` | `Batch(dominant_class="leaflet", classifier_confidence=0.95, ...)` with otherwise valid inputs and `review=True` → no confidence flag in `review_reasons` |
| `test_model_file_missing_uses_stub` | `predict_components(batch_id="B0008")` with no `models/palm_cnn.pt` → returns dict with `source == "csv_lookup_simulation"` (stub is used, no error) |
| `test_image_without_model_raises` | `predict_components(image=b"fake")` with no model file → raises `NotImplementedError` with message containing `"simulation"` |
| `test_mixed_dominant_class_is_missing_input` | `Batch(dominant_class="mixed", weight_t=5, moisture_pct=30, region="Qassim")` → `decide()` → `"composition"` in `missing_inputs`, `"mixed"` in clarification |
| `test_bad_image_quality_is_missing_input` | `Batch(image_quality="blurry", dominant_class="leaflet", weight_t=5, moisture_pct=30, region="Qassim")` → `decide()` → `"composition"` in `missing_inputs`, `"photo"` in clarification |

### Todo List

- [ ] Create `tests/test_classifier.py` with the nine tests listed above.
- [ ] Import only from `src.classifier`, `src.engine`, `src.data`, `src.config` — no new
  fixtures needed.
- [ ] For `test_mixed_class_gives_low_confidence`: scan `load_data().batches` for a batch
  where the max `pct_*` column < 50, or construct a synthetic one with `batch_id` lookup
  not needed (just check the stub's `dom == "mixed"` logic directly with a monkeypatched `_df`
  or by passing a known mixed batch_id).

### Relevant Context

- Existing `test_unusable_image_asks_for_new_photo` in `test_robustness.py:62–67` — do not
  duplicate identically; write the new test to additionally check `missing_inputs`.
- `conftest.py` only sets `sys.path` — no shared fixtures to reuse or extend.

---

## Regression Safety

| Change | Effect on `decisions.csv` rows | Effect on `test_engine.py` |
|---|---|---|
| A — classifier confidence derivation | `predict_components` not called by `decide()` or `test_engine.py` | None |
| B — `classify_image` tool | New tool, no existing code path changed | None |
| C — new `Batch` fields | Default `None`; all existing tests omit them → ignored | None |
| C — confidence review flag | Only fires when `classifier_confidence` is not `None`; existing batches have `None` | None |
| D — new test file | Additive only | None |
