# Operator agent
Archetypes (challenge doc p.6-9): Decision Gatekeeper (ship/hold/review), Human-AI Boundary Manager (ask/escalate, no auto-dispatch), Cognitive Load Reducer (reasons + top 3).
Rule: **numbers come only from tested Python** (`src/engine.py`). The LLM/agent only asks, routes, explains.

| Tool (`src/tools.py`) | Input | Output |
|---|---|---|
| check_inputs | batch dict | `{missing:[...], question}` |
| check_eligibility | batch dict | eligible plant/products, rejection reasons, `borderline` flags |
| cost_options | batch dict | top 3 with revenue, processing, transport, loading, trip, net |
| check_consolidation | batch, held ids, trip_sar | `credible / pending_information / not_applicable` + pool |
| decide_batch | batch dict | outcome, top 3, reasons, review_reasons, record_id (audit) |
| confirm_dispatch | record_id, operator | confirmation event; never dispatches |

Escalate (HUMAN_REVIEW) when: input missing; composition unverified; moisture/fiber within margin of a limit (config); a borderline reading would add >= 50 SAR; margin < 5 SAR/t; contamination > 6%.
Audit: `outputs/audit_log.jsonl` stores inputs, config + hash, data file hashes, outcome, options.
Demo (`python -m src.agent`, batch B0012): (1) no moisture -> ASK; (2) moisture 20.9% -> ESCALATE (panels limit 20%, +755 SAR at stake); (3) re-measured 18.2% -> PROPOSE ship to AlAhsa panels, needs operator confirmation. A pure optimizer would have shipped nothing or guessed.
