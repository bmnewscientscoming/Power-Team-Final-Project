"""Auditable decision record (JSON lines). Dispatch is never automatic: an operator must confirm."""
import hashlib, json, uuid
from datetime import datetime, timezone
from pathlib import Path
from dataclasses import asdict

from .config import ROOT

LOG = ROOT / "outputs" / "audit_log.jsonl"
_SHIP = "SHIP"


def _append(rec, path=None):
    p = Path(path) if path else LOG
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as f:
        f.write(json.dumps(rec, default=str) + "\n")


def _read_log(path=None) -> dict:
    """Return {record_id: decision_record} for all 'decision' events in the log."""
    p = Path(path) if path else LOG
    if not p.exists():
        return {}
    records = {}
    with p.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("event") == "decision":
                records[rec["record_id"]] = rec
    return records


def record_decision(batch, result, cfg, data, path=None) -> str:
    rid = uuid.uuid4().hex[:10]
    cfg_hash = hashlib.sha256(json.dumps(cfg.as_dict(), sort_keys=True).encode()).hexdigest()[:12]
    _append(dict(event="decision", record_id=rid, ts=datetime.now(timezone.utc).isoformat(), inputs=asdict(batch),
                 config=cfg.as_dict(), config_hash=cfg_hash, data_hashes=data.file_hashes, outcome=result["outcome"],
                 headline=result["headline"], top_options=result["top_options"], review_reasons=result["review_reasons"],
                 reasons=result["reasons"], operator_confirmed=False, data_status="ILLUSTRATIVE placeholders"), path)
    return rid


def confirm_dispatch(record_id: str, operator: str, path=None) -> dict:
    """Records an operator's confirmation. It does NOT dispatch anything; a real system would call the TMS here."""
    records = _read_log(path)
    if record_id not in records:
        raise ValueError(f"unknown record_id {record_id!r}")
    if records[record_id]["outcome"] != _SHIP:
        raise ValueError(f"record {record_id!r} has outcome {records[record_id]['outcome']!r}, not SHIP")
    ev = dict(event="operator_confirmation", record_id=record_id, operator=operator,
              ts=datetime.now(timezone.utc).isoformat(), dispatched=False)
    _append(ev, path)
    return ev
