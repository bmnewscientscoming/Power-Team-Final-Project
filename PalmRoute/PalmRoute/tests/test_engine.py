import copy
import pandas as pd
import pytest

from src.audit import confirm_dispatch, record_decision
from src.baseline import baseline_nearest
from src.config import load_config
from src.data import DataError, load_data
from src.engine import (CONSOLIDATE, NO_ELIGIBLE, REVIEW, SHIP, UNECONOMICAL, Batch, batch_from_row, decide)

D, CFG = load_data(), load_config()
ROWS = {r.batch_id: r for r in D.batches.itertuples()}


def dec(bid, cfg=CFG, **kw):
    return decide(batch_from_row(ROWS[bid]), D, cfg, **kw)


# ---------- regression vs the reference decisions.csv (agreement is a check, not proof of correctness) ----------
def test_regression_against_reference():
    ref = pd.read_csv(D.data_dir / "decisions.csv").set_index("batch_id")
    total = 0
    for bid, row in ROWS.items():
        r = dec(bid, review=False); e = ref.loc[bid]
        assert r["strict_decision"] == e.decision, bid
        assert (r["strict_plant"] or "") == (e.plant_id if isinstance(e.plant_id, str) else ""), bid
        assert round(r["strict_net"]) == round(e.net_value_sar), bid
        total += round(r["strict_net"])
    assert total == 79592


def test_153_not_shipped():
    n = sum(dec(b, review=False)["strict_decision"] == "leave_or_local_use" for b in ROWS)
    assert n == 153


# ---------- hard rules from the brief ----------
def test_wet_batches_never_biochar_or_panels():
    for bid, r in ROWS.items():
        res = dec(bid, review=False)
        if r.moisture_pct > 25: assert res["strict_decision"] != "biochar", bid
        if r.moisture_pct > 20: assert res["strict_decision"] != "panels", bid


def test_short_fiber_never_textile():
    for bid, r in ROWS.items():
        if r.fiber_length_cm < 8: assert dec(bid, review=False)["strict_decision"] != "textile_fiber", bid


def test_wet_constructed_batch_rejected_for_biochar():
    b = Batch(region="Riyadh", weight_t=5, moisture_pct=45, composition=dict(frond=0, rachis=100, leaflet=0, fiber=0, seed=0), fiber_length_cm=10)
    r = decide(b, D, CFG, review=False)
    assert r["recommended"] is None or r["recommended"]["product"] != "biochar"
    assert any(x["product"] == "biochar" and x["reason"] == "moisture_too_high" for x in r["rejections"])


def test_1000km_low_value_is_not_worth_moving():
    d2 = copy.copy(D); d2.dist = {**D.dist, **{("Madinah", p): 1000.0 for p in D.plants}}
    b = Batch(region="Madinah", weight_t=5, moisture_pct=40, composition=dict(frond=0, rachis=0, leaflet=100, fiber=0, seed=0), fiber_length_cm=3)
    r = decide(b, d2, CFG, review=False)
    assert r["outcome"] == UNECONOMICAL and r["strict_decision"] == "leave_or_local_use"
    assert "distance" in r["reasons"][0] and "1000" in r["reasons"][0]


# ---------- the three demo examples + no-eligible ----------
def test_example_profitable_shipment():
    r = dec("B0008")
    assert r["outcome"] == SHIP and r["recommended"]["product"] == "compost" and r["recommended"]["plant_id"] == "P4"
    assert round(r["recommended"]["batch_net"]) == 708 and len(r["top_options"]) == 3


def test_example_uneconomical_shipment():
    r = dec("B0003")
    assert r["outcome"] == UNECONOMICAL and round(r["top_options"][0]["batch_net"]) == -588
    assert "distance" in r["reasons"][0]


def test_example_human_review_borderline_moisture():
    r = dec("B0012")
    assert r["outcome"] == REVIEW and "re-measure" in r["review_reasons"][0]
    assert r["provisional_outcome"] in (SHIP, UNECONOMICAL)


def test_no_eligible_facility_explains_moisture():
    r = dec("B0014")
    assert r["outcome"] == NO_ELIGIBLE and any("moisture" in s for s in r["reasons"])


def test_thin_margin_goes_to_review():
    assert dec("B0001")["outcome"] == REVIEW and dec("B0001", review=False)["strict_decision"] == "compost"


# ---------- inputs, uncertainty, consolidation ----------
def test_missing_moisture_asks_one_question():
    b = batch_from_row(ROWS["B0003"]); b.moisture_pct = None
    r = decide(b, D, CFG)
    assert r["outcome"] == REVIEW and r["missing_inputs"] == ["moisture_pct"] and "moisture" in r["clarification"]


def test_dominant_class_only_is_screening_review():
    b = Batch(region="Qassim", weight_t=4, moisture_pct=35, dominant_class="leaflet", composition_source="dominant_only")
    r = decide(b, D, CFG)
    assert r["outcome"] == REVIEW and "unverified" in r["review_reasons"][0]


def test_missing_fiber_length_blocks_textile_and_requests_measurement():
    b = batch_from_row(ROWS["B0004"]); b.fiber_length_cm = None
    r = decide(b, D, CFG)
    assert all(o["product"] != "textile_fiber" for o in r["top_options"])
    assert any(x["reason"] == "fiber_length_missing" for x in r["rejections"])


def test_consolidation_needs_trip_charge_and_compatible_batches():
    assert dec("B0029")["consolidation"]["status"] in ("not_applicable",) or dec("B0029")["outcome"] != CONSOLIDATE
    cfg = CFG.replace(trip_sar=400)
    pool = [batch_from_row(r) for r in D.batches.itertuples()]
    r = decide(batch_from_row(ROWS["B0029"]), D, cfg, pool=pool)
    assert r["outcome"] == CONSOLIDATE and r["consolidation"]["status"] == "credible"
    c = r["consolidation"]
    assert c["pooled_net"] > 0 and c["total_weight_t"] <= cfg.truck_capacity_t and len(c["batch_ids"]) >= 2
    assert decide(batch_from_row(ROWS["B0029"]), D, cfg)["consolidation"]["status"] in ("pending_information", "not_applicable")


def test_transport_cost_is_configurable_and_changes_result():
    cheap, dear = CFG.replace(transport_sar_per_t_km=0.1), CFG.replace(transport_sar_per_t_km=1.0)
    assert dec("B0003", cheap, review=False)["top_options"][0]["batch_net"] > dec("B0003", dear, review=False)["top_options"][0]["batch_net"]
    a, b = dec("B0008", CFG, review=False)["recommended"], dec("B0008", dear, review=False)["recommended"]
    assert abs(b["transport_total"] / a["transport_total"] - 1.0 / 0.45) < 0.02


def test_engine_never_worse_than_nearest_baseline_per_batch():
    for bid, r in ROWS.items():
        b = batch_from_row(r)
        assert dec(bid, review=False)["strict_net"] >= baseline_nearest(b, D, CFG)["batch_net"] - 1e-9


# ---------- data layer, audit ----------
def test_data_validation_rejects_bad_files(tmp_path):
    for n in ["batches", "products", "plants", "distances_km"]:
        (tmp_path / f"{n}.csv").write_text((D.data_dir / f"{n}.csv").read_text())
    df = pd.read_csv(tmp_path / "batches.csv"); df.loc[0, "moisture_pct"] = 150; df.to_csv(tmp_path / "batches.csv", index=False)
    with pytest.raises(DataError): load_data(tmp_path)


def test_audit_confirmation_does_not_dispatch(tmp_path):
    p = tmp_path / "log.jsonl"; b = batch_from_row(ROWS["B0008"]); r = decide(b, D, CFG)
    rid = record_decision(b, r, CFG, D, path=p); ev = confirm_dispatch(rid, "operator1", path=p)
    assert ev["dispatched"] is False and len(p.read_text().splitlines()) == 2


def test_api_decide():
    from fastapi.testclient import TestClient
    from src.api import app
    c = TestClient(app)
    j = c.post("/decide", json={"batch_id": "B0008"}).json()
    assert j["outcome"] == "SHIP" and j["recommended"]["product"] == "compost"
    j = c.post("/decide", json={"region": "Hail", "weight_t": 3}).json()
    assert j["outcome"] == "HUMAN_REVIEW" and j["missing_inputs"]
    assert c.post("/decide", json={"batch_id": "nope"}).status_code == 404
