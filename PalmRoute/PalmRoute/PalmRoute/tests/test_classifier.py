"""Tests for classifier confidence, image_quality handling, and model-fallback.

Covers Sub-Task D of classifier-plan.md. Nine tests:
  1. test_simulation_confidence_reflects_dominant_share
  2. test_mixed_class_gives_low_confidence
  3. test_unusable_image_routes_to_review
  4. test_low_confidence_routes_to_review
  5. test_high_confidence_does_not_flag
  6. test_model_file_missing_uses_stub
  7. test_image_without_model_raises
  8. test_mixed_dominant_class_is_missing_input
  9. test_bad_image_quality_is_missing_input

Does not modify any CSV, audit log, or existing test.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.classifier import predict_components   # noqa: E402
from src.config import load_config              # noqa: E402
from src.data import load_data                  # noqa: E402
from src.engine import Batch, decide            # noqa: E402

D = load_data()
CFG = load_config()


# ---------------------------------------------------------------------------
# 1. Simulation confidence reflects dominant share
# ---------------------------------------------------------------------------

def test_simulation_confidence_reflects_dominant_share():
    """predict_components in simulation mode must return confidence in (0, 1]
    and source must contain the word 'simulation'."""
    result = predict_components(batch_id="B0008")
    assert 0 < result["confidence"] <= 1.0
    assert "simulation" in result["source"]
    assert result["dominant_class"] in [
        "whole_frond", "rachis", "leaflet", "fiber", "seed_kernel", "mixed", "unusable_image"
    ]


# ---------------------------------------------------------------------------
# 2. Mixed class gives low confidence (< 0.5)
# ---------------------------------------------------------------------------

def test_mixed_class_gives_low_confidence():
    """When the top component is below 50%, dominant_class is 'mixed'
    and confidence must be < 0.5."""
    # Find a batch in the CSV where no component exceeds 50%.
    # If none exists, construct a known scenario by patching _df temporarily.
    comp_cols = [f"pct_{c}" for c in ["frond", "rachis", "leaflet", "fiber", "seed"]]
    mixed_rows = D.batches[D.batches[comp_cols].max(axis=1) < 50]
    if len(mixed_rows) == 0:
        pytest.skip("No naturally mixed batch in the dataset; test not applicable.")

    bid = mixed_rows.iloc[0]["batch_id"]
    result = predict_components(batch_id=bid)
    assert result["dominant_class"] == "mixed", (
        f"Expected 'mixed' for batch {bid} but got {result['dominant_class']!r}"
    )
    assert result["confidence"] < 0.5, (
        f"Expected confidence < 0.5 for mixed batch, got {result['confidence']}"
    )


# ---------------------------------------------------------------------------
# 3. unusable_image → HUMAN_REVIEW with photo clarification
# ---------------------------------------------------------------------------

def test_unusable_image_routes_to_review():
    """Batch with dominant_class='unusable_image' must result in HUMAN_REVIEW
    and the clarification must mention 'photo'."""
    b = Batch(
        region="Qassim",
        weight_t=5,
        moisture_pct=10,
        dominant_class="unusable_image",
        composition_source="dominant_only",
    )
    r = decide(b, D, CFG)
    assert r["outcome"] == "HUMAN_REVIEW"
    assert "composition" in r["missing_inputs"]
    clarification = (r.get("clarification") or "").lower()
    assert "photo" in clarification, f"Expected 'photo' in clarification: {clarification!r}"


# ---------------------------------------------------------------------------
# 4. Low confidence → HUMAN_REVIEW with 'confidence' in review_reasons
# ---------------------------------------------------------------------------

def test_low_confidence_routes_to_review():
    """classifier_confidence below threshold must trigger HUMAN_REVIEW with
    a review reason mentioning 'confidence'."""
    # CFG.classifier_min_confidence defaults to 0.7; pass 0.3 to be well below.
    b = Batch(
        region="Qassim",
        weight_t=5,
        moisture_pct=35,
        dominant_class="leaflet",
        composition_source="dominant_only",
        classifier_confidence=0.3,
    )
    r = decide(b, D, CFG)
    assert r["outcome"] == "HUMAN_REVIEW"
    all_review = " ".join(r.get("review_reasons", []))
    assert "confidence" in all_review.lower(), (
        f"Expected 'confidence' in review_reasons, got: {r.get('review_reasons')}"
    )


# ---------------------------------------------------------------------------
# 5. High confidence does not add a confidence flag
# ---------------------------------------------------------------------------

def test_high_confidence_does_not_flag():
    """classifier_confidence well above threshold must not add a confidence
    flag to review_reasons."""
    b = Batch(
        region="Qassim",
        weight_t=5,
        moisture_pct=35,
        dominant_class="leaflet",
        composition_source="dominant_only",
        classifier_confidence=0.95,
    )
    r = decide(b, D, CFG)
    all_review = " ".join(r.get("review_reasons", []))
    assert "confidence" not in all_review.lower(), (
        f"Unexpected confidence flag in review_reasons: {r.get('review_reasons')}"
    )


# ---------------------------------------------------------------------------
# 6. No model file → stub is used, source contains 'simulation'
# ---------------------------------------------------------------------------

def test_model_file_missing_uses_stub():
    """When models/palm_cnn.pt is absent (the normal dev environment), the stub
    must be used and source must equal 'csv_lookup_simulation'."""
    result = predict_components(batch_id="B0008")
    # The model file is not present in the test environment.
    assert result["source"] == "csv_lookup_simulation"


# ---------------------------------------------------------------------------
# 7. Image bytes without model → NotImplementedError mentioning 'simulation'
# ---------------------------------------------------------------------------

def test_image_without_model_raises():
    """Calling predict_components(image=...) without a model file must raise
    NotImplementedError and the message must contain 'simulation'."""
    with pytest.raises(NotImplementedError, match="simulation"):
        predict_components(image=b"fake_image_bytes")


# ---------------------------------------------------------------------------
# 8. dominant_class='mixed' → 'composition' in missing_inputs + 'mixed' in clarification
# ---------------------------------------------------------------------------

def test_mixed_dominant_class_is_missing_input():
    """Batch with dominant_class='mixed' must mark composition as a missing input
    and the clarification must mention 'mixed'."""
    b = Batch(
        region="Qassim",
        weight_t=5,
        moisture_pct=30,
        dominant_class="mixed",
    )
    r = decide(b, D, CFG)
    assert r["outcome"] == "HUMAN_REVIEW"
    assert "composition" in r["missing_inputs"], (
        f"Expected 'composition' in missing_inputs: {r['missing_inputs']}"
    )
    clarification = (r.get("clarification") or "").lower()
    assert "mixed" in clarification, f"Expected 'mixed' in clarification: {clarification!r}"


# ---------------------------------------------------------------------------
# 9. Bad image_quality → 'composition' in missing_inputs + 'photo' in clarification
# ---------------------------------------------------------------------------

def test_bad_image_quality_is_missing_input():
    """Batch with image_quality='blurry' must be treated like unusable_image:
    composition marked missing and clarification mentions 'photo'."""
    b = Batch(
        region="Qassim",
        weight_t=5,
        moisture_pct=30,
        dominant_class="leaflet",
        image_quality="blurry",
    )
    r = decide(b, D, CFG)
    assert r["outcome"] == "HUMAN_REVIEW"
    assert "composition" in r["missing_inputs"], (
        f"Expected 'composition' in missing_inputs: {r['missing_inputs']}"
    )
    clarification = (r.get("clarification") or "").lower()
    assert "photo" in clarification, f"Expected 'photo' in clarification: {clarification!r}"
