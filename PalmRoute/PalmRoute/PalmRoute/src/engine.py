"""Step 2: deterministic decision engine. No ML, no randomness, every number traceable.

Outcomes: SHIP | NO_ELIGIBLE_FACILITY | UNECONOMICAL_INDIVIDUALLY | CONSOLIDATION_CANDIDATE | HUMAN_REVIEW
All prices/yields/costs come from the CSVs and config.json. They are ILLUSTRATIVE placeholders.
"""
import math
from dataclasses import dataclass
from typing import Optional

from .config import Config, load_config

_DEFAULT_CFG: Optional["Config"] = None


def _default_cfg() -> "Config":
    global _DEFAULT_CFG
    if _DEFAULT_CFG is None:
        _DEFAULT_CFG = load_config()
    return _DEFAULT_CFG


from .data import COMP, DataBundle

SHIP = "SHIP"
NO_ELIGIBLE = "NO_ELIGIBLE_FACILITY"
UNECONOMICAL = "UNECONOMICAL_INDIVIDUALLY"
CONSOLIDATE = "CONSOLIDATION_CANDIDATE"
REVIEW = "HUMAN_REVIEW"
LEAVE = "leave_or_local_use"   # label used by the reference decisions.csv
# CSV keeps the reference id "drilling_fluid" (regression); users always see the cautious label.
PRODUCT_LABELS = {"drilling_fluid": "LCM (lost circulation material) - potential application, subject to verified specs"}


def label(p): return PRODUCT_LABELS.get(p, p)


@dataclass
class Batch:
    region: str
    weight_t: Optional[float]
    moisture_pct: Optional[float]
    composition: Optional[dict] = None        # pct per component (frond, rachis, leaflet, fiber, seed)
    fiber_length_cm: Optional[float] = None   # measured directly (not from a photo)
    contamination_pct: float = 0.0
    composition_source: str = "verified"      # verified | csv_simulation | dominant_only
    dominant_class: Optional[str] = None      # photo-model output, stored separately from composition
    batch_id: Optional[str] = None
    date: Optional[str] = None
    classifier_confidence: Optional[float] = None  # 0–1 from predict_components(); None = not supplied
    image_quality: Optional[str] = None            # "ok"|"blurry"|"dark"|"not_flat"; None = not supplied


def validate_batch(b: Batch) -> list:
    """Return a list of 'invalid <field>' strings for physically impossible values."""
    errs = []
    if not math.isfinite(b.weight_t) or b.weight_t <= 0:
        errs.append("invalid weight_t")
    if b.moisture_pct is not None and (not math.isfinite(b.moisture_pct) or b.moisture_pct < 0 or b.moisture_pct > 100):
        errs.append("invalid moisture_pct")
    if not math.isfinite(b.contamination_pct) or b.contamination_pct < 0 or b.contamination_pct > 100:
        errs.append("invalid contamination_pct")
    if b.fiber_length_cm is not None and (not math.isfinite(b.fiber_length_cm) or b.fiber_length_cm < 0):
        errs.append("invalid fiber_length_cm")
    if b.composition is not None and any(not math.isfinite(v) or v < 0 for v in b.composition.values()):
        errs.append("invalid composition")
    return errs


def batch_from_row(r, cfg: "Config" = None) -> Batch:
    _cfg = cfg if cfg is not None else _default_cfg()
    raw_fl = float(r.fiber_length_cm)
    pct_fiber = float(getattr(r, "pct_fiber", 0.0))
    fiber_length_cm = (None if raw_fl == 0.0 and pct_fiber > _cfg.zero_length_suspect_pct_fiber
                       else raw_fl)
    return Batch(batch_id=r.batch_id, date=r.date, region=r.region, weight_t=float(r.weight_t),
                 moisture_pct=float(r.moisture_pct), fiber_length_cm=fiber_length_cm,
                 contamination_pct=float(r.contamination_pct),
                 composition={c: float(getattr(r, f"pct_{c}")) for c in COMP},
                 composition_source="csv_simulation")


def _value(b, q, suit, km, cfg):
    gross = q.yield_t_per_t_input * q.price_sar_per_t * suit
    transport = cfg.transport_sar_per_t_km * km
    per_t = gross - q.process_cost_sar_per_t_input - transport - cfg.loading_sar_per_t
    w = b.weight_t
    trips = math.ceil(w / cfg.truck_capacity_t) if cfg.truck_capacity_t > 0 else 1
    trip_total = trips * cfg.trip_sar
    return dict(km=km, suitability=suit, gross_per_t=gross, process_per_t=q.process_cost_sar_per_t_input,
                transport_per_t=transport, loading_per_t=cfg.loading_sar_per_t,
                net_before_transport_per_t=gross - q.process_cost_sar_per_t_input,
                net_per_t=per_t, revenue_total=w * gross, processing_total=w * q.process_cost_sar_per_t_input,
                transport_total=w * transport, loading_total=w * cfg.loading_sar_per_t,
                trip_total=trip_total, batch_net=w * per_t - trip_total)


def evaluate_options(b: Batch, data: DataBundle, cfg: Config, comp=None):
    """Returns (eligible_options, rejections). A rejection with borderline=True carries the numbers it would have had."""
    comp = comp or b.composition
    ok, rej = [], []
    for pid, info in data.plants.items():
        km = data.dist.get((b.region, pid))
        for prod in info["products"]:
            base = dict(plant_id=pid, plant=info["name"], product=prod, product_label=label(prod))
            if km is None:
                rej.append({**base, "reason": "no_route", "detail": f"no distance {b.region}->{pid}", "borderline": False}); continue
            q = data.products.loc[prod]
            m, fl = b.moisture_pct, b.fiber_length_cm
            reason = detail = None; border = False
            if m < q.moist_min or m > q.moist_max:
                low = m < q.moist_min
                gap = q.moist_min - m if low else m - q.moist_max
                reason = "moisture_too_low" if low else "moisture_too_high"
                detail = f"moisture {m:.1f}% vs {prod} range {q.moist_min:g}-{q.moist_max:g}%"
                border = bool(gap <= cfg.moisture_margin_pts)
            elif q.min_fiber_cm > 0 and fl is None:
                reason, detail, border = "fiber_length_missing", f"{prod} needs measured fiber length >= {q.min_fiber_cm:g} cm", True
            elif q.min_fiber_cm > 0 and fl < q.min_fiber_cm:
                reason = "fiber_too_short"
                detail = f"fiber {fl:.1f} cm < {prod} minimum {q.min_fiber_cm:g} cm"
                border = bool((q.min_fiber_cm - fl) <= cfg.fiber_margin_cm)
            suit = sum(comp.get(c, 0) / 100 * q[f"suit_{c}"] for c in COMP) * (1 - b.contamination_pct / 100)
            if reason is None and suit < cfg.min_suitability:
                suit_no_contam = sum(comp.get(c, 0) / 100 * q[f"suit_{c}"] for c in COMP)
                if suit_no_contam >= cfg.min_suitability:
                    reason = "high_contamination"
                    detail = (f"contamination {b.contamination_pct:.1f}% reduces suitability to {suit:.2f} "
                              f"below gate {cfg.min_suitability:g}")
                else:
                    reason, detail = "low_suitability", f"suitability {suit:.2f} < gate {cfg.min_suitability:g}"
            if reason:
                r = {**base, "reason": reason, "detail": detail, "borderline": border}
                if border and suit >= cfg.min_suitability:
                    r["option"] = {**base, **_value(b, q, suit, km, cfg)}
                rej.append(r)
            else:
                ok.append({**base, **_value(b, q, suit, km, cfg)})
    ok.sort(key=lambda o: o["batch_net"], reverse=True)
    return ok, rej


def _near_limit_flags(b, o, data, cfg):
    q = data.products.loc[o["product"]]; f = []
    if q.moist_max - b.moisture_pct < cfg.moisture_margin_pts:
        f.append(f"moisture {b.moisture_pct:.1f}% is within {cfg.moisture_margin_pts:g} pts of {o['product']} limit {q.moist_max:g}% - re-measure")
    if q.moist_min > 0 and b.moisture_pct - q.moist_min < cfg.moisture_margin_pts:
        f.append(f"moisture {b.moisture_pct:.1f}% is within {cfg.moisture_margin_pts:g} pts of {o['product']} minimum {q.moist_min:g}% - re-measure")
    if q.min_fiber_cm > 0 and b.fiber_length_cm is not None and b.fiber_length_cm - q.min_fiber_cm < cfg.fiber_margin_cm:
        f.append(f"fiber length {b.fiber_length_cm:.1f} cm is within {cfg.fiber_margin_cm:g} cm of minimum {q.min_fiber_cm:g} cm - re-measure")
    return f


def _r(x):
    if isinstance(x, float): return round(x, 2)
    if isinstance(x, dict): return {k: _r(v) for k, v in x.items()}
    if isinstance(x, list): return [_r(v) for v in x]
    return x


def _why_uneconomical(o):
    if o["net_before_transport_per_t"] <= 0:
        return (f"low value: {label(o['product'])} earns {o['gross_per_t']:.0f} SAR/t but processing costs "
                f"{o['process_per_t']:.0f} SAR/t, so it loses money even before transport")
    return (f"distance: best option {label(o['product'])} at {o['plant']} earns {o['net_before_transport_per_t']:.0f} SAR/t after processing, "
            f"but transport over {o['km']:.0f} km costs {o['transport_per_t']:.0f} SAR/t"
            + (f" (+{o['loading_per_t']:.0f} loading)" if o['loading_per_t'] else "")
            + (f" and a {o['trip_total']:.0f} SAR trip charge" if o['trip_total'] else ""))


def decide(b: Batch, data: DataBundle, cfg: Config, pool: Optional[list] = None, review: Optional[bool] = None) -> dict:
    from .consolidation import find_pool
    review = cfg.review_enabled if review is None else review
    out = dict(batch_id=b.batch_id, region=b.region, weight_t=b.weight_t, outcome=None, headline="", recommended=None,
               top_options=[], rejections=[], reasons=[], review_reasons=[], missing_inputs=[], clarification=None,
               consolidation={"status": "not_applicable"}, strict_decision=LEAVE, strict_plant=None, strict_net=0.0,
               illustrative=True, composition_source=b.composition_source)
    # ---- 0. physical validity checks (NaN, negative, out-of-range) ----
    _inv = validate_batch(b)
    if _inv:
        out.update(outcome=REVIEW, reasons=_inv, headline=f"Invalid input values: {', '.join(_inv)}")
        return out
    # ---- 1. input checks (what is missing or untrustworthy?) ----
    miss = []
    if not b.weight_t or b.weight_t <= 0: miss.append("weight_t")
    if b.moisture_pct is None: miss.append("moisture_pct")
    if b.region not in data.regions: miss.append("region")
    comp, screening = b.composition, False
    # Treat bad image_quality the same as unusable_image (ask for a new photo).
    effective_dominant = b.dominant_class
    if b.image_quality is not None and b.image_quality != "ok":
        effective_dominant = "unusable_image"
    if comp is None and effective_dominant:
        if effective_dominant == "unusable_image":
            miss.append("composition")
        elif effective_dominant == "mixed":
            miss.append("composition")
        else:
            screening = True
            share = cfg.assumed_dominant_share * 100
            comp = {c: 0.0 for c in COMP}; comp[effective_dominant.replace("whole_", "").replace("seed_kernel", "seed")] = share
    elif comp is None:
        miss.append("composition")
    elif b.composition_source == "dominant_only":
        screening = True
    if miss:
        ask = {"weight_t": "What is the batch weight in tonnes?", "moisture_pct": "What is the measured moisture (%)?",
               "region": f"Which collection region? Known: {', '.join(data.regions)}",
               "composition": (
                   "The photo could not be classified. Please retake and upload a clearer image."
                   if effective_dominant == "unusable_image"
                   else "Photo class is mixed — verify composition directly."
                   if effective_dominant == "mixed"
                   else "I need either a verified composition (%) or at least the dominant residue class from the photo."
               )}
        out.update(outcome=REVIEW, missing_inputs=miss, clarification=ask[miss[0]],
                   headline=f"Cannot decide yet - missing: {', '.join(miss)}", reasons=[f"missing input: {m}" for m in miss])
        return out
    flags = []
    if b.classifier_confidence is not None and b.classifier_confidence < cfg.classifier_min_confidence:
        flags.append(
            f"classifier confidence {b.classifier_confidence:.0%} < threshold "
            f"{cfg.classifier_min_confidence:.0%} - verify composition before dispatch"
        )
    if screening:
        flags.append("composition is unverified (dominant class only) - screening estimate, verify composition before dispatch")
    if not screening and abs(sum(comp.values()) - 100) > cfg.comp_sum_tolerance_pts:
        flags.append(f"composition sums to {sum(comp.values()):.1f}%, not 100% - re-check")
    # ---- 2. technical eligibility + economics ----
    ok, rej = evaluate_options(b, data, cfg, comp)
    out["rejections"] = [{k: v for k, v in r.items() if k != "option"} for r in rej]
    winners = [o for o in ok if o["batch_net"] > 0]
    win = winners[0] if winners else None
    if win:
        out["strict_decision"], out["strict_plant"], out["strict_net"] = win["product"], win["plant_id"], win["batch_net"]
    out["top_options"] = [_r(o) for o in ok[:3]]
    # ---- 3. uncertainty flags ----
    border = [r["option"] for r in rej if r.get("option") and r["option"]["batch_net"] > 0]
    if border:
        bb = max(border, key=lambda o: o["batch_net"]); gain = bb["batch_net"] - (win["batch_net"] if win else 0)
        if gain >= cfg.borderline_min_gain_sar:
            rr = next(r for r in rej if r.get("option") is not None and r["option"] is bb)
            flags.append(f"{bb['product']} at {bb['plant']} would add {gain:.0f} SAR but is rejected on a borderline reading "
                         f"({rr['detail']}) - re-measure before deciding")
    if win:
        flags += _near_limit_flags(b, win, data, cfg)
        if 0 < win["net_per_t"] < cfg.thin_margin_sar_per_t:
            flags.append(f"margin is only {win['net_per_t']:.1f} SAR/t - within the error of illustrative prices; confirm with real quotes")
        if b.contamination_pct > cfg.max_contamination_pct:
            flags.append(f"contamination {b.contamination_pct:.1f}% exceeds review threshold {cfg.max_contamination_pct:g}% - inspect")
    # ---- 4. outcome ----
    if win:
        out["recommended"] = _r(win)
        out["outcome"], out["headline"] = SHIP, (f"Ship {b.weight_t:g} t to {win['plant']} as {label(win['product'])}: "
                                                 f"net {win['batch_net']:.0f} SAR")
        out["reasons"] = [f"best of {len(ok)} eligible options; transport {win['transport_total']:.0f} SAR, "
                          f"processing {win['processing_total']:.0f} SAR, revenue {win['revenue_total']:.0f} SAR"]
    elif not ok:
        out["outcome"] = NO_ELIGIBLE
        seen, lines = set(), []
        for r in rej:
            k = (r["product"], r["reason"])
            if k not in seen: seen.add(k); lines.append(f"{r['product']}: {r['detail']}")
        out["headline"] = "No technically eligible facility/product for this batch"
        out["reasons"] = lines[:8]
    else:
        best = ok[0]
        out["outcome"], out["headline"] = UNECONOMICAL, f"Eligible, but shipping alone loses {abs(best['batch_net']):.0f} SAR - hold or use locally"
        out["reasons"] = [_why_uneconomical(best)]
        if cfg.trip_sar <= 0:
            out["consolidation"] = {"status": "not_applicable", "note": "No fixed trip charge is configured, so pooling cannot change per-tonne economics."}
        elif pool is None:
            out["consolidation"] = {"status": "pending_information", "note": "No other held batches supplied; provide batches in the same region to test pooling."}
        else:
            p = find_pool(b, best, pool, data, cfg)
            if p:
                out["outcome"], out["consolidation"] = CONSOLIDATE, {"status": "credible", **_r(p)}
                out["headline"] = (f"Hold and consolidate with {len(p['batch_ids'])-1} other batch(es): pooled net {p['pooled_net']:.0f} SAR "
                                   f"({p['total_weight_t']:.1f} t to {p['plant']} as {label(p['product'])})")
            else:
                out["consolidation"] = {"status": "pending_information", "note": "No compatible held batches make the pooled trip profitable yet."}
    if flags and review:
        out["review_reasons"] = flags
        out["provisional_outcome"] = out["outcome"]
        out["outcome"] = REVIEW
        out["headline"] = "Human review: " + flags[0]
    return out
