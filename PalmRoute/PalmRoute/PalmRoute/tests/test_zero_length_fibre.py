"""Zero fibre length next to a real fibre fraction = 'not measured', not 'no fibre'.
Covers batch_from_row's conversion, that it honours the Config it is given, and the end-to-end decision."""
from collections import namedtuple

from src.config import load_config
from src.data import load_data
from src.engine import REVIEW, SHIP, batch_from_row, decide

D, CFG = load_data(), load_config()
ROWS = {r.batch_id: r for r in D.batches.itertuples()}  # type: ignore[attr-defined]
Row = namedtuple("Row", "batch_id date region weight_t moisture_pct fiber_length_cm contamination_pct "
                        "pct_frond pct_rachis pct_leaflet pct_fiber pct_seed")


def row(fiber_length_cm, pct_fiber=90.0, region="Qassim"):
    rest = (100 - pct_fiber) / 4
    return Row("T1", "2026-10-01", region, 8.0, 15.0, fiber_length_cm, 2.0, rest, rest, rest, pct_fiber, rest)


def rejection(res, product):
    return next(x for x in res["rejections"] if x["product"] == product)


# (a) high fibre fraction + length 0 -> None
def test_zero_length_with_high_pct_fiber_becomes_unmeasured():
    assert batch_from_row(ROWS["B0180"], CFG).fiber_length_cm is None          # pct_fiber 8.4, length 0


# (b) low fibre fraction + length 0 -> stays 0.0 ("no fibre")
def test_zero_length_with_low_pct_fiber_stays_zero():
    assert batch_from_row(ROWS["B0017"], CFG).fiber_length_cm == 0.0           # pct_fiber 1.9, length 0


def test_real_measurement_is_never_touched():
    assert batch_from_row(row(12.0), CFG).fiber_length_cm == 12.0
    assert batch_from_row(row(0.4), CFG).fiber_length_cm == 0.4


# the threshold comes from the Config that is passed, not from a hidden constant
def test_threshold_is_read_from_the_config_passed_in():
    assert batch_from_row(ROWS["B0180"], CFG.replace(zero_length_suspect_pct_fiber=10.0)).fiber_length_cm == 0.0
    assert batch_from_row(ROWS["B0017"], CFG.replace(zero_length_suspect_pct_fiber=1.0)).fiber_length_cm is None


def test_default_threshold_matches_config_json():
    assert CFG.zero_length_suspect_pct_fiber == 5.0


def test_without_cfg_argument_config_json_is_used():
    assert batch_from_row(ROWS["B0180"]).fiber_length_cm is None


# (c) end to end: textile_fiber is the best option near the Qassim plant
def test_unmeasured_fibre_near_textile_plant_goes_to_human_review():
    res = decide(batch_from_row(row(0.0), CFG), D, CFG)
    assert res["outcome"] == REVIEW
    assert rejection(res, "textile_fiber")["reason"] == "fiber_length_missing"
    assert "re-measure" in " ".join(res["review_reasons"]).lower()


def test_same_batch_with_a_real_length_ships_as_textile():
    res = decide(batch_from_row(row(12.0), CFG), D, CFG)
    assert res["outcome"] == SHIP and res["top_options"][0]["product"] == "textile_fiber"


def test_truly_fibre_free_batch_is_not_sent_to_review_for_fibre():
    res = decide(batch_from_row(row(0.0, pct_fiber=1.9), CFG), D, CFG)
    assert rejection(res, "textile_fiber")["reason"] == "fiber_too_short"
