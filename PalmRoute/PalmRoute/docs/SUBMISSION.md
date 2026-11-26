# Submission text (adapt), demo script, checklist
## Problem / solution (draft)
Palm-residue collection sites must decide, batch by batch, whether moving material to a plant pays. The answer depends on composition, moisture, fiber length, distance and processing cost, yet operators decide by habit. We hypothesize (to be validated with site operators) that unclear economics contributes to residue being left or burned. Our decision-support prototype takes a batch (photo-assisted composition class, measured weight, moisture, fiber length), checks which facility/product pairs are technically eligible, computes net value after processing and transport, and returns ship / no eligible facility / uneconomical alone / consolidation candidate / human review, with a top-3 ranking and plain reasons. A deterministic, tested Python engine produces every number; an agent asks for missing inputs and escalates uncertain cases; dispatch always needs operator confirmation. On illustrative simulated data (300 batches) it earned SAR 74,421 -> 79,590 versus a nearest-facility baseline under identical rules; these figures use placeholder prices and are not evidence of real savings.
## Technology statement
IBM Bob IDE (project built and reviewed with Bob; sessions in `bob_sessions/`), Python, pandas, FastAPI, Streamlit; optional watsonx Orchestrate tools (state only if built). Vision and sensors are stubs; no model accuracy is claimed. Data: synthetic, illustrative.
## 3-minute demo
0:00 Problem, user (collection-site operator), hypothesis. 0:25 Dashboard: B0008 -> SHIP, top 3, breakdown. 1:00 B0003 -> uneconomical, "distance" reason; slide transport slider. 1:25 Agent (`python -m src.agent` or Orchestrate): ask moisture -> 20.9% escalate -> 18.2% propose; confirm button logs audit. 2:10 Baseline + sensitivity charts. 2:35 Bob screenshots, honest limits, next step: real quotes + photo model. 2:55 Close.
## Final checklist
- [ ] Repo with `bob_sessions/` screenshots from every member (guide p.26-27)
- [ ] 3-min video on YouTube (challenge doc p.3), shows problem, user, solution, features, demo
- [ ] Written problem/solution + working prototype link; technology statement
- [ ] Data sources listed; no confidential/personal data; "illustrative" labels visible
- [ ] Tests pass; README run steps verified on a clean machine
- [ ] Claims match evidence (no vision/savings claim)
