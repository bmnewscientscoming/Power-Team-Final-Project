"""Step 4: moisture sensor STUB. Later: read an ESP32 capacitive sensor (serial/MQTT) behind the same signature."""
from .data import load_data

_df = None


def read_moisture(batch_id: str) -> float:
    global _df
    if _df is None:
        _df = load_data().batches.set_index("batch_id")
    return float(_df.loc[batch_id, "moisture_pct"])
