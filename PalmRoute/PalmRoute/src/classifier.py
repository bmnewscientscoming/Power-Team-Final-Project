"""Step 3: image classifier STUB with a fixed interface.
A real model (YOLO / CNN trained on labeled photos) must keep this signature and return shape.
Until a model is trained AND evaluated on held-out photos, nothing here is a vision claim.
"""
import importlib
from pathlib import Path

from .config import load_config
from .data import COMP, load_data

CLASSES = ["whole_frond", "rachis", "leaflet", "fiber", "seed_kernel", "mixed", "unusable_image"]
_MAP = {"frond": "whole_frond", "rachis": "rachis", "leaflet": "leaflet", "fiber": "fiber", "seed": "seed_kernel"}
_df = None

# Lazy singleton for the real model (None when models/palm_cnn.pt is absent).
_model = None
_model_loaded = False   # tracks whether we've tried to load


def _load_model():
    """Try to load models/palm_cnn.pt once. Returns the model or None.
    torch is imported inside this function so the module stays importable
    when PyTorch is not installed.
    """
    global _model, _model_loaded
    if _model_loaded:
        return _model
    _model_loaded = True
    root = Path(load_config.__code__.co_filename).resolve().parent.parent  # project root
    model_path = root / "models" / "palm_cnn.pt"
    if not model_path.exists():
        _model = None
        return None
    try:
        torch = importlib.import_module("torch")
        _model = torch.load(model_path, map_location="cpu")
        _model.eval()
    except Exception:
        _model = None
    return _model


def predict_components(image=None, batch_id=None) -> dict:
    """Returns {composition_pct, dominant_class, confidence, image_quality, fiber_length_cm_estimate, source}.
    composition_pct is a model ESTIMATE; verified composition is stored separately by the operator.
    fiber_length_cm_estimate must NOT gate textile eligibility in real use (measure it directly).

    confidence: 0.0–1.0 (derived from dominant component share in simulation mode).
    image_quality: "ok" | "blurry" | "dark" | "not_flat"
    source: "csv_lookup_simulation" (stub) | model identifier (real model)
    """
    global _df

    # ---- Real-model path (models/palm_cnn.pt present) ----
    model = _load_model()
    if image is not None:
        if model is not None:
            # Placeholder: real inference not yet implemented.
            raise NotImplementedError("real model inference not yet implemented")
        raise NotImplementedError(
            "No trained model at models/palm_cnn.pt. Use batch_id for simulation."
        )

    # ---- Simulation path (CSV lookup) ----
    if batch_id is None:
        raise NotImplementedError(
            "No trained model at models/palm_cnn.pt. Use batch_id for simulation."
        )
    if _df is None:
        _df = load_data().batches.set_index("batch_id")
    r = _df.loc[batch_id]
    comp = {c: float(r[f"pct_{c}"]) for c in COMP}
    top = max(comp, key=comp.get)
    if comp[top] >= 50:
        dom = _MAP[top]
        confidence = round(comp[top] / 100, 4)
    else:
        dom = "mixed"
        confidence = round(comp[top] / 100, 4)   # explicitly low for mixed
    return dict(
        composition_pct=comp,
        dominant_class=dom,
        confidence=confidence,
        image_quality="ok",
        fiber_length_cm_estimate=float(r["fiber_length_cm"]),
        source="csv_lookup_simulation",
    )
