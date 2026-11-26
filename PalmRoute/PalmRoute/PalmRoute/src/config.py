"""Configuration. Every number here is an illustrative assumption (see config.json)."""
import json
from dataclasses import dataclass, asdict, fields
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    transport_sar_per_t_km: float = 0.45   # ASSUMPTION - replace with a real haulier quote
    loading_sar_per_t: float = 0.0         # optional loading/handling charge per tonne
    trip_sar: float = 0.0                  # optional fixed charge per truck trip
    truck_capacity_t: float = 20.0
    min_suitability: float = 0.4           # eligibility gate carried over from the reference version
    review_enabled: bool = True
    moisture_margin_pts: float = 1.5       # within this of a product limit -> measurement is "uncertain"
    fiber_margin_cm: float = 0.5
    max_contamination_pct: float = 6.0
    thin_margin_sar_per_t: float = 5.0     # SHIP with less than this margin/t is too thin to trust illustrative prices
    comp_sum_tolerance_pts: float = 2.0
    borderline_min_gain_sar: float = 50.0
    classifier_min_confidence: float = 0.7
    assumed_dominant_share: float = 0.6
    pool_window_days: int = 30
    pool_min_batches: int = 2
    zero_length_suspect_pct_fiber: float = 5.0

    def replace(self, **kw) -> "Config":
        d = asdict(self); d.update(kw); return Config(**d)

    def as_dict(self): return asdict(self)


def load_config(path=None, **overrides) -> Config:
    path = Path(path) if path else ROOT / "config.json"
    raw = json.loads(path.read_text()) if path.exists() else {}
    names = {f.name for f in fields(Config)}
    cfg = Config(**{k: v for k, v in raw.items() if k in names})
    return cfg.replace(**overrides) if overrides else cfg
