"""Pooling check. Only credible when a fixed trip charge makes pooling matter AND compatible batches exist."""
import math
from datetime import date
from .data import COMP


def _d(s):
    try: return date.fromisoformat(s)
    except Exception: return None


def find_pool(focal, option, others, data, cfg):
    from .engine import evaluate_options
    q = data.products.loc[option["product"]]
    partners = []
    for o in others:
        if o.batch_id == focal.batch_id or o.region != focal.region or o.moisture_pct is None or o.composition is None:
            continue
        if cfg.pool_window_days and focal.date and o.date:
            a, b = _d(focal.date), _d(o.date)
            if a and b and abs((a - b).days) > cfg.pool_window_days: continue
        ok, _ = evaluate_options(o, data, cfg)
        m = [x for x in ok if x["plant_id"] == option["plant_id"] and x["product"] == option["product"]]
        if m and m[0]["batch_net"] <= 0:           # partner is also held (uneconomical alone)
            partners.append((o, m[0]))
    partners.sort(key=lambda t: t[1]["net_per_t"], reverse=True)
    best = None; members = [(focal, option)]; w = focal.weight_t
    for o, opt in partners:
        if w + o.weight_t > cfg.truck_capacity_t: continue
        members.append((o, opt)); w += o.weight_t
        if len(members) < cfg.pool_min_batches: continue
        tw = sum(m.weight_t for m, _ in members)
        blended = sum(m.moisture_pct * m.weight_t for m, _ in members) / tw
        if not (q.moist_min <= blended <= q.moist_max): continue
        net = sum(m.weight_t * x["net_per_t"] for m, x in members) - math.ceil(tw / cfg.truck_capacity_t) * cfg.trip_sar
        if net > 0 and (best is None or net > best["pooled_net"]):
            best = dict(batch_ids=[m.batch_id for m, _ in members], total_weight_t=tw, pooled_net=net,
                        plant=option["plant"], plant_id=option["plant_id"], product=option["product"],
                        blended_moisture_pct=blended, trip_sar=cfg.trip_sar,
                        caveat="Assumes the listed batches are physically co-located and blend linearly; operator must confirm.")
    return best
