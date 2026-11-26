"""Operator agent (rule-based orchestration; an LLM / watsonx Orchestrate can replace the dialogue layer).
Policy: ASK when an input is missing, ACT (call tools) when complete, ESCALATE when uncertain, PROPOSE only with operator confirmation."""
from . import tools


def run_turn(fields: dict) -> dict:
    chk = tools.check_inputs(fields)
    if chk["missing"]:
        return {"action": "ASK", "question": chk["question"], "missing": chk["missing"]}
    d = tools.decide_batch(fields)
    oc = d["outcome"]
    if oc == "HUMAN_REVIEW":
        return {"action": "ESCALATE", "summary": d["headline"], "what_to_check": d["review_reasons"], "record_id": d["record_id"]}
    if oc == "SHIP":
        return {"action": "PROPOSE", "summary": d["headline"], "requires": "operator confirmation (tools.confirm_dispatch)",
                "top_options": d["top_options"], "record_id": d["record_id"]}
    return {"action": "HOLD", "summary": d["headline"], "why": d["reasons"], "consolidation": d["consolidation"], "record_id": d["record_id"]}


if __name__ == "__main__":   # python -m src.agent  -> scripted demo: ask -> escalate -> propose
    import json
    from .data import COMP, load_data
    row = load_data().batches.set_index("batch_id").loc["B0012"]
    base = dict(batch_id="B0012", region=row.region, weight_t=float(row.weight_t), date=row.date,
                fiber_length_cm=float(row.fiber_length_cm), contamination_pct=float(row.contamination_pct),
                composition={c: float(row[f"pct_{c}"]) for c in COMP})
    for label, extra in [("1. Operator gives weight/composition, no moisture", {}),
                         ("2. Operator reads moisture 20.9%", {"moisture_pct": 20.9}),
                         ("3. After turning the pile, re-measure 18.2%", {"moisture_pct": 18.2})]:
        print(f"\n--- {label}\n" + json.dumps(run_turn({**base, **extra}), indent=2, default=str)[:900])
