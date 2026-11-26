"""Step 5a: FastAPI. Run: uvicorn src.api:app --reload   then open http://127.0.0.1:8000/docs"""
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .config import load_config
from .data import COMP, load_data
from .engine import Batch, batch_from_row, decide

app = FastAPI(title="Palm residue routing (ILLUSTRATIVE data)")
DATA, CFG = load_data(), load_config()


class DecideRequest(BaseModel):
    batch_id: Optional[str] = Field(None, description="Existing batch in batches.csv (simulation mode)")
    region: Optional[str] = None
    weight_t: Optional[float] = None
    moisture_pct: Optional[float] = None
    fiber_length_cm: Optional[float] = None
    contamination_pct: float = 0.0
    composition: Optional[dict] = Field(None, description="pct per component: frond, rachis, leaflet, fiber, seed")
    dominant_class: Optional[str] = None
    date: Optional[str] = None
    trip_sar: Optional[float] = None
    transport_sar_per_t_km: Optional[float] = None


@app.get("/health")
def health(): return {"ok": True, "data_status": "illustrative placeholders", "config": CFG.as_dict()}


@app.post("/decide")
def decide_endpoint(req: DecideRequest):
    cfg = CFG.replace(**{k: v for k, v in dict(trip_sar=req.trip_sar, transport_sar_per_t_km=req.transport_sar_per_t_km).items() if v is not None})
    if req.batch_id:
        rows = DATA.batches[DATA.batches.batch_id == req.batch_id]
        if rows.empty: raise HTTPException(404, f"unknown batch_id {req.batch_id}")
        b = batch_from_row(next(rows.itertuples()), cfg)
        for k in ("moisture_pct", "weight_t", "fiber_length_cm"):      # allow overriding a measurement
            if getattr(req, k) is not None: setattr(b, k, getattr(req, k))
    else:
        b = Batch(batch_id=None, region=req.region, weight_t=req.weight_t, moisture_pct=req.moisture_pct,
                  fiber_length_cm=req.fiber_length_cm, contamination_pct=req.contamination_pct, composition=req.composition,
                  composition_source="verified" if req.composition else "dominant_only", dominant_class=req.dominant_class, date=req.date)
    pool = [batch_from_row(r, cfg) for r in DATA.batches.itertuples()] if cfg.trip_sar > 0 else None
    return decide(b, DATA, cfg, pool=pool)
