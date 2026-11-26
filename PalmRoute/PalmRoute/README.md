# PalmRoute

PalmRoute helps a palm-residue collection operator decide whether to ship a batch, hold it, combine loads, or check a measurement. Each recommendation comes from the original deterministic routing engine. All facility locations, yields, costs and distances are illustrative university-demo data.

## Launch

Install Python 3.11 or newer (tested with Python 3.12). Extract the entire ZIP first. From the directory containing the extracted PalmRoute folder, run these commands in a terminal:

```bash
cd PalmRoute
python -m pip install -r requirements.txt
python -m streamlit run app/dashboard.py
```

Open http://localhost:8501, or the Local URL printed by Streamlit. On Windows with the Python Launcher, you can substitute `py -3.12` for `python` in both commands.

| Demo username | Demo password |
| --- | --- |
| operator | PalmDemo26! |

The login page shows these credentials. To use private credentials, set both environment variables `PALMROUTE_USER` and `PALMROUTE_PASSWORD` before starting Streamlit. The demo hint is hidden when either variable is set. Sign out from the sidebar. On narrow screens, use the sidebar toggle at the top left.

> **Audit-trail note:** The default credentials above are for the demo only. Every sign-in with the demo account is recorded as the user `operator`, so the audit trail is not meaningful for real accountability until `PALMROUTE_USER` and `PALMROUTE_PASSWORD` are set to individual values.

## A three-minute judge walkthrough

1. Sign in and choose **Add batch**. Select Madinah, enter 11 t, 39.9% moisture, 4% contamination, and 7.8 cm fibre length. Select measured shares and enter 0.1% whole frond, 12.9% frond stem, 84.8% leaflets, 1.6% palm fibre and 0.6% date pits. These reproduce the illustrative B0008 sample.
2. Choose **Add and evaluate**. The result opens directly on the new operator-added batch. It recommends compost at Madinah Plant, with an estimated net of about 708 SAR. Open the cost breakdown to trace the estimate.
3. Choose **Compare costs**, enter a 100 SAR fixed trip charge, then **Compare estimates**. The individual batch earns 100 SAR less. Use **Apply trial to this batch** to keep those costs.
4. Choose **Save decision**, then open **Decision history**. The record preserves the inputs, cost assumptions, recommendation and data fingerprints at the time of saving. A separate checkbox and confirmation button on a saved Ship recommendation record an operator’s demo approval. All physical dispatch remains outside PalmRoute.
5. Sign out. On your next sign-in, search **Batches** by the new PR identifier or region. You can revisit the original decision in history even after editing measurements.

The overview ranks current batches using their applied costs. It shows the oldest collection requiring review, highest shipping net, largest loss on the best individual route, and highest combined trip value when pooling qualifies. Ties use batch ID order.

## Examples in the supplied data

| Sample | What to demonstrate |
| --- | --- |
| B0008 | Ship to Madinah Plant for compost. |
| B0003 | Hold in Hail. The best eligible individual route loses about 588 SAR. |
| B0012 | Review 20.9% moisture against the 20% panels limit. Use **Update measurements** to enter a new reading. |
| B0014 | Hold because the measured moisture excludes every facility/product option. |
| B0029 | Compare a 400 SAR fixed trip charge. Inspect the proposed partners and combined value before applying. Co-location requires an operator check. |

## Data and persistence

- `data/batches.csv` contains the original 300 illustrative samples. The register lists all batches together in collection-date order. Search by ID or region, then choose Open on a batch card inside the scrollable list.
- `data/plants.csv` and `data/distances_km.csv` define the facilities, supported products and region-to-facility distances. `data/products.csv` supplies the yield, price, processing cost and technical limits for each product. `config.json` supplies the default transport and review assumptions.
- The engine calculates estimated batch net as sales revenue less processing, transport, loading and fixed trip costs. Combined value applies to the whole shared trip. A review estimate is provisional.
- `outputs/workspace.sqlite3` is created on first sign-in. It stores operator batches, edits, applied cost trials, saved decisions and confirmations. Retain this file when moving the demo. The supplied archive starts with an empty history.
- History also reads existing `outputs/audit_log.jsonl` entries from the original dashboard or CLI when present. `data/decisions.csv` remains the reference for regression tests.
- The bundled classifier (`src/classifier.py`) and moisture sensor (`src/sensors.py`) are CSV-lookup simulations — no trained model or hardware sensor is present. `src/llm_agent.py` runs with a rule-based stub unless a real `llm_fn` callable is supplied to `LLMAgent`. watsonx Orchestrate is **not** integrated or tested; `wxo/tools/decide_batch.py` is an untested `@tool` wrapper stub.

## Verify and run other project components

From inside the PalmRoute directory:

```bash
python -m pytest -q
python -m uvicorn src.api:app --reload
```

The second command launches the optional original developer API on http://127.0.0.1:8000/docs. It runs separately from the signed-in demo workspace. The original analysis and scripted agent remain available with `python analysis/run_analysis.py` and `python -m src.agent`.

`python -m pytest -q` currently reports **68 passed**. The suite includes `tests/test_robustness.py`, `tests/test_classifier.py`, `tests/test_llm_agent.py`, and `tests/test_llm_agent_extra.py`, as well as `tests/test_engine.py` and `tests/test_workspace.py`. The regression suite checks the original 300-batch reference, including 153 unshipped and 79,592 SAR summed from rounded batch values. The workspace test covers invalid credentials, batch creation, recommendations, trial comparison and application, explicit save and confirmation, history, sign-out, persistence, measurement edits and a shared trip. Run it with `python -m pytest tests/test_workspace.py -q`.

The redesigned app was exercised with Streamlit's AppTest runner. Browser rendering at desktop and mobile sizes was not verified in the build environment. [Streamlit app testing documentation](https://docs.streamlit.io/develop/concepts/app-testing/get-started)

## Development notes

The following plan documents record design decisions and are kept in the repository for reference:

- [`robustness-plan.md`](robustness-plan.md) — edge-case and robustness expansion plan
- [`llm-operator-agent-plan.md`](../llm-operator-agent-plan.md) — LLM operator agent design notes
- [`classifier-plan.md`](classifier-plan.md) — image classifier design and future-model notes
