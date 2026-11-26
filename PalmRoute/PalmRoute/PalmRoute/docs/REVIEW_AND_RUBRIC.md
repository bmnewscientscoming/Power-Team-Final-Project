# Candid review, document rules, rubric map

## Which document governs
Challenge doc (KSA, Energy & Oil, p.3-4, English copy p.12-13): track and theme, data rules, mandatory Bob, 3-min YouTube video. Program guide: tooling, accounts, deliverables (p.10), rubric (p.11-12), `bob_sessions` (p.26-27). They differ: the guide's p.5 lists banking/healthcare/government/sports topics; **the KSA challenge doc governs the topic** (Track 2). Mandatory: Bob IDE + task-summary screenshots, 3-min video, written problem/solution + prototype link, technology statement, repo. Optional: watsonx.ai/Orchestrate (challenge doc: "highly advised"; guide: optional), Bob Shell. Data: no confidential/client/personal/social-media data; list public sources used.

## Gaps that hurt under the rubric (highest impact first)
1. **Everything quantitative is synthetic.** SAR 79,592 and 153/300 test the code, not the world. Fix: one real haulier quote (SAR/t-km), one real compost or biochar price, ask for permission to use them; label everything else illustrative.
2. **Vision is a stub.** No claim until a model is tested on held-out photos (docs/CLASSIFIER_RECIPE.md).
3. **Suitability mixes eligibility and value.** It is a gate (0.4), a revenue multiplier, and a weighted score with no physical basis; contamination scales it linearly; yield ignores composition. Split into (a) hard specs: moisture range, min fiber, max contamination, max share of unacceptable components; (b) yield = f(composition) from lab data; (c) price grade. Kept as-is here only for regression; reason codes are reported separately.
4. **No real-user evidence** for design/usability: run the dashboard with 2-3 operators or domain people.
5. **No time dimension**: "hold" ignores storage cost, decay, seasonality.
6. Novelty: biomass supply-chain optimization is a mature field (e.g. Wang et al., Biomass and Bioenergy 146, 2021; Energies 17(11):2542, 2024; Liu et al., BioResources 21(3), 2026). Do not claim "first logistics optimizer". Defensible, narrower claim: per-batch, quality-aware, explainable ship/hold/review at the collection point with an operator workflow, for date-palm residues in KSA. I did not find a date-palm-specific tool in a few searches; that is not proof of absence.
7. Context sources I checked: Faiad et al., Sustainability 14(3):1134 (2022) (KSA residue burning, >200,000 t/yr biomass attributed to a cited source); Bouzidi et al., BioResources 21(2) (2026) (KSA ~2 Mt dates, ~30-40 M palms, notes older residue figures were overstated); Kavvadias et al. review on compost and biochar from date-palm residues. Why collection is low remains a **hypothesis to validate** (interviews, 5-10 sites).

## Schema changes
Needed for demo: `moisture_basis` (wet basis), data `source` + `quote_date` columns, LCM display label (done in code). Can wait: plant `capacity_t`, `min_lot_t`, `gate_fee`, per-plant prices, `max_contamination_pct` and `max_share_*` per product, haulage fixed cost and travel time, batch `storage_days`.

## Rubric map (5 points each)
| Criterion | Can show now | Evidence | Missing |
|---|---|---|---|
| Completeness & feasibility | End-to-end pipeline, 5 outcomes, API, dashboard, agent tools | 20 tests, regression vs decisions.csv, `bob_sessions` | real quotes, real model, Orchestrate integration |
| Creativity & innovation | Per-batch quality-aware routing + review gate + audit | baseline comparison, agent demo | literature check by team, real photo model |
| Design & usability | One-screen decision with reasons and top 3 | dashboard screenshots | operator test, Arabic UI |
| Effectiveness & efficiency | Baseline comparison, sensitivity | `outputs/*.png/csv` | real-data validation, pilot timing |
Simulation result (illustrative data): engine SAR 79,590 vs nearest-eligible baseline SAR 74,421 (+6.9%), ship-all baseline SAR 13,170; engine spends more on transport (25,358 vs 13,355 SAR) to earn more.
