"""Robustness tests for PalmRoute. These are written to FAIL on the current code (red).
Goal of the Bob Agent step: make them pass WITHOUT breaking tests/test_engine.py (regression 153 / 79,592 SAR).
Each test = one verified weakness. Do not weaken a test to make it pass; fix the code.
"""
import math
from typing import Any

import pytest

from src.audit import confirm_dispatch, record_decision
from src.config import load_config
from src.data import load_data
from src.engine import Batch, batch_from_row, decide

D, CFG = load_data(), load_config()
RACHIS = dict(frond=0, rachis=100, leaflet=0, fiber=0, seed=0)


def make(**kw):
    base: dict[str, Any] = dict(region="Qassim", weight_t=5, moisture_pct=10, composition=RACHIS,
                                fiber_length_cm=10, composition_source="verified")
    base.update(kw)
    return Batch(**base)


def text(r):
    return " ".join([r["headline"], r.get("clarification") or "", *r["reasons"], *r["review_reasons"]]).lower()


# ---- W1: impossible measurements must be reported as invalid input, not as "no eligible facility" ----
@pytest.mark.parametrize("field,value", [("moisture_pct", -5), ("moisture_pct", 150), ("weight_t", -3),
                                         ("contamination_pct", 120), ("fiber_length_cm", -1)])
def test_impossible_measurement_is_flagged_invalid(field, value):
    r = decide(make(**{field: value}), D, CFG)
    assert r["outcome"] == "HUMAN_REVIEW", f"{field}={value} gave {r['outcome']}"
    assert "invalid" in text(r) and field.split("_")[0] in text(r)


def test_negative_composition_is_invalid_not_shipped():
    r = decide(make(composition=dict(frond=-50, rachis=150, leaflet=0, fiber=0, seed=0)), D, CFG)
    assert r["outcome"] == "HUMAN_REVIEW" and "invalid" in text(r)


def test_nan_inputs_are_invalid():
    r = decide(make(moisture_pct=math.nan), D, CFG)
    assert r["outcome"] == "HUMAN_REVIEW" and "invalid" in text(r)


# ---- W2: a batch larger than one truck needs more than one trip charge ----
def test_trip_charge_scales_with_number_of_trucks():
    cfg = CFG.replace(trip_sar=400)               # truck_capacity_t = 20
    r = decide(make(weight_t=60), D, cfg, review=False)
    assert r["recommended"]["trip_total"] == pytest.approx(400 * math.ceil(60 / cfg.truck_capacity_t))


# ---- W3: very high contamination is a stated reason, not a silent score penalty ----
def test_heavy_contamination_is_named_in_reasons():
    r = decide(make(contamination_pct=90), D, CFG)
    assert "contamination" in text(r)


# ---- W4: an unusable photo must ask for a new photo, not produce a "screening estimate" ----
def test_unusable_image_asks_for_new_photo():
    b = Batch(region="Qassim", weight_t=5, moisture_pct=10, dominant_class="unusable_image",
              composition_source="dominant_only")
    r = decide(b, D, CFG)
    assert r["outcome"] == "HUMAN_REVIEW" and "photo" in text(r)
    assert not any("screening estimate" in x for x in r["review_reasons"])


# ---- W5: an operator confirmation must refer to a real SHIP record ----
def test_confirm_unknown_record_is_rejected(tmp_path):
    with pytest.raises(Exception):
        confirm_dispatch("does-not-exist", "operator1", path=tmp_path / "log.jsonl")


def test_confirm_non_ship_record_is_rejected(tmp_path):
    p = tmp_path / "log.jsonl"
    row = next(iter(D.batches[D.batches.batch_id == "B0003"].itertuples()))      # outcome = UNECONOMICAL
    b = batch_from_row(row); res = decide(b, D, CFG)
    assert res["outcome"] != "SHIP"
    rid = record_decision(b, res, CFG, D, path=p)
    with pytest.raises(Exception):
        confirm_dispatch(rid, "operator1", path=p)
