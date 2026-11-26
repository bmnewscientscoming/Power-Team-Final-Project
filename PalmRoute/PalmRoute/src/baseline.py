"""Baseline: nearest eligible facility.
Rules (stated for the submission):
 1. Same inputs, same technical eligibility checks, same cost assumptions as the engine.
 2. Consider only plants that have at least one technically eligible product for the batch.
 3. Pick the NEAREST such plant (ties: lowest plant_id).
 4. At that plant pick the eligible product with the highest net value per tonne.
 5. decline=True: decline the shipment if its batch net value <= 0 (same rule as the engine).
    decline=False: ship anyway (naive 'always send it to the nearest plant').
"""
from .engine import evaluate_options


def baseline_nearest(b, data, cfg, decline=True):
    ok, _ = evaluate_options(b, data, cfg)
    if not ok:
        return dict(ships=False, product=None, plant_id=None, batch_net=0.0, transport_cost=0.0, tonnes=0.0)
    near = min({o["plant_id"]: o["km"] for o in ok}.items(), key=lambda kv: (kv[1], kv[0]))[0]
    o = max([x for x in ok if x["plant_id"] == near], key=lambda x: x["net_per_t"])
    if decline and o["batch_net"] <= 0:
        return dict(ships=False, product=o["product"], plant_id=near, batch_net=0.0, transport_cost=0.0, tonnes=0.0, declined=True)
    return dict(ships=True, product=o["product"], plant_id=near, batch_net=o["batch_net"],
                transport_cost=o["transport_total"] + o["loading_total"] + o["trip_total"], tonnes=b.weight_t)
