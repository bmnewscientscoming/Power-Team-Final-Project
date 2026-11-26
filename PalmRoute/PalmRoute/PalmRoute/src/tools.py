"""Named tools for the agent. Thin, JSON-in/JSON-out wrappers over tested Python. ALL numbers come from src/engine.py.
These are the functions to register in watsonx Orchestrate (see docs/BOB_GUIDE.md)."""
from .audit import confirm_dispatch as _confirm, record_decision as _record
from .classifier import predict_components as _predict
from .config import load_config
from .data import COMP, load_data
from .engine import Batch, batch_from_row, decide, evaluate_options

_data, _cfg = None, None


def _ctx(cfg_overrides=None):
    global _data, _cfg
    if _data is None: _data = load_data()
    if _cfg is None: _cfg = load_config()
    return _data, (_cfg.replace(**cfg_overrides) if cfg_overrides else _cfg)


def make_batch(f: dict) -> Batch:
    comp = f.get("composition")
    return Batch(batch_id=f.get("batch_id"), date=f.get("date"), region=f.get("region"), weight_t=f.get("weight_t"),
                 moisture_pct=f.get("moisture_pct"), fiber_length_cm=f.get("fiber_length_cm"),
                 contamination_pct=f.get("contamination_pct", 0.0), composition=comp,
                 composition_source=f.get("composition_source", "verified" if comp else "dominant_only"),
                 dominant_class=f.get("dominant_class"))


def check_inputs(batch: dict) -> dict:
    """Which required inputs are missing? Returns {missing:[...], question: str|None}."""
    data, cfg = _ctx(); r = decide(make_batch(batch), data, cfg)
    return {"missing": r["missing_inputs"], "question": r["clarification"]}


def check_eligibility(batch: dict) -> dict:
    """Technical eligibility per (plant, product): eligible list + rejection reasons. No prices involved in the gate."""
    data, cfg = _ctx(); b = make_batch(batch)
    ok, rej = evaluate_options(b, data, cfg, b.composition)
    return {"eligible": [{k: o[k] for k in ("plant_id", "product", "suitability")} for o in ok],
            "rejected": [{k: r[k] for k in ("plant_id", "product", "reason", "detail", "borderline")} for r in rej]}


def cost_options(batch: dict) -> dict:
    """Value after processing, transport and configured charges for the top options."""
    data, cfg = _ctx(); r = decide(make_batch(batch), data, cfg, review=False)
    return {"top_options": r["top_options"]}


def check_consolidation(batch: dict, held_batch_ids: list = None, trip_sar: float = None) -> dict:
    data, cfg = _ctx({"trip_sar": trip_sar} if trip_sar is not None else None)
    pool = [batch_from_row(r, cfg) for r in data.batches[data.batches.batch_id.isin(held_batch_ids or [])].itertuples()] if held_batch_ids else None
    return decide(make_batch(batch), data, cfg, pool=pool, review=False)["consolidation"]


def decide_batch(batch: dict, log: bool = True) -> dict:
    data, cfg = _ctx(); b = make_batch(batch); r = decide(b, data, cfg)
    if log: r["record_id"] = _record(b, r, cfg, data)
    return r


def confirm_dispatch(record_id: str, operator: str) -> dict:
    try:
        return _confirm(record_id, operator)
    except ValueError as e:
        return {"error": str(e), "record_id": record_id}


def classify_image(batch_id: str) -> dict:
    """Classify a batch by its CSV record (simulation). Returns composition_pct,
    dominant_class, confidence, image_quality, fiber_length_cm_estimate, source.
    No accuracy claim is implied by the confidence value."""
    try:
        return _predict(batch_id=batch_id)
    except KeyError:
        return {"error": f"batch_id not found: {batch_id}"}


TOOL_SPECS = [
    dict(name="check_inputs", description="List missing required inputs and the one question to ask the operator."),
    dict(name="check_eligibility", description="Technical eligibility of each plant/product for the batch, with rejection reasons."),
    dict(name="cost_options", description="Top options with revenue, processing, transport and net value (SAR, illustrative)."),
    dict(name="check_consolidation", description="Whether pooling with held batches in the same region is credible (needs trip charge)."),
    dict(name="decide_batch", description="Full decision with outcome, top 3 options, reasons; writes the audit record."),
    dict(name="confirm_dispatch", description="Record operator confirmation. Never dispatches by itself."),
    dict(name="classify_image", description="Classify a batch image (simulation via CSV lookup). Returns dominant_class and confidence. No accuracy claim."),
]
