"""Step 1: data layer. Loads the five CSVs, validates columns, ranges and joins."""
import hashlib
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .config import ROOT

COMP = ["frond", "rachis", "leaflet", "fiber", "seed"]
BATCH_COLS = ["batch_id", "date", "region", "weight_t"] + [f"pct_{c}" for c in COMP] + \
             ["moisture_pct", "fiber_length_cm", "contamination_pct"]
PRODUCT_COLS = ["product", "yield_t_per_t_input", "price_sar_per_t", "process_cost_sar_per_t_input"] + \
               [f"suit_{c}" for c in COMP] + ["moist_min", "moist_max", "min_fiber_cm"]


class DataError(ValueError):
    pass


@dataclass
class DataBundle:
    batches: pd.DataFrame
    products: pd.DataFrame          # indexed by product
    plants: dict                    # plant_id -> {"name":..., "products":[...]}
    dist: dict                      # (region, plant_id) -> km
    file_hashes: dict
    data_dir: Path

    @property
    def regions(self): return sorted({r for r, _ in self.dist})


def _need(df, cols, name):
    miss = [c for c in cols if c not in df.columns]
    if miss:
        raise DataError(f"{name}: missing columns {miss}")


def _range(df, col, lo, hi, name):
    bad = df[(df[col] < lo) | (df[col] > hi) | df[col].isna()]
    if len(bad):
        raise DataError(f"{name}.{col}: {len(bad)} values outside [{lo}, {hi}] or missing")


def load_data(data_dir=None) -> DataBundle:
    d = Path(data_dir) if data_dir else ROOT / "data"
    files = {n: d / f"{n}.csv" for n in ["batches", "products", "plants", "distances_km"]}
    for n, p in files.items():
        if not p.exists():
            raise DataError(f"missing file {p}")
    b = pd.read_csv(files["batches"]); pr = pd.read_csv(files["products"])
    pl = pd.read_csv(files["plants"]); di = pd.read_csv(files["distances_km"])
    _need(b, BATCH_COLS, "batches"); _need(pr, PRODUCT_COLS, "products")
    _need(pl, ["plant_id", "name", "products"], "plants"); _need(di, ["region", "plant_id", "km"], "distances_km")
    if b.batch_id.duplicated().any():
        raise DataError("batches: duplicate batch_id")
    if (b.weight_t <= 0).any():
        raise DataError("batches.weight_t must be > 0")
    for c in [f"pct_{x}" for x in COMP] + ["contamination_pct"]:
        _range(b, c, 0, 100, "batches")
    _range(b, "moisture_pct", 0, 100, "batches"); _range(b, "fiber_length_cm", 0, 1000, "batches")
    s = b[[f"pct_{c}" for c in COMP]].sum(axis=1)
    if ((s - 100).abs() > 1.0).any():
        raise DataError(f"batches: composition does not sum to 100 for {int(((s-100).abs()>1.0).sum())} rows")
    for c in [f"suit_{x}" for x in COMP]:
        _range(pr, c, 0, 1, "products")
    _range(pr, "yield_t_per_t_input", 0, 1, "products")
    if (pr.moist_min > pr.moist_max).any():
        raise DataError("products: moist_min > moist_max")
    pr = pr.set_index("product")
    plants = {r.plant_id: {"name": r.name, "products": r.products.split("|")} for r in pl.itertuples()}
    for pid, info in plants.items():
        unk = [x for x in info["products"] if x not in pr.index]
        if unk:
            raise DataError(f"plants: {pid} lists products with no row in products.csv: {unk}")
    if (di.km < 0).any():
        raise DataError("distances_km: negative km")
    dist = {(r.region, r.plant_id): float(r.km) for r in di.itertuples()}
    for region in b.region.unique():
        for pid in plants:
            if (region, pid) not in dist:
                raise DataError(f"distances_km: no distance for region {region} -> {pid}")
    hashes = {n: hashlib.sha256(p.read_bytes()).hexdigest()[:12] for n, p in files.items()}
    return DataBundle(b, pr, plants, dist, hashes, d)
