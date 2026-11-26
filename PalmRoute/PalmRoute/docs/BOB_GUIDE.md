# IBM Bob guide: exact steps
Rules from the program guide: Bob IDE is mandatory (guide p.16); every member uploads Bob task-summary screenshots to `bob_sessions/` in the final repo (guide p.26-27); use the hackathon Bob account (team `ibm-skillsbuild-ell`, 150 Bobcoins per member, guide p.9, 15). Check your version is current: Bob docs state older IDE builds stop working after 30 Sep 2026 (https://bob.ibm.com/docs/ide).

## A. Open the project
1. Unzip `PalmRoute`. Bob IDE: **File > Open Folder** > `PalmRoute`. You should see `src/`, `docs/`, `AGENTS.md`.
2. Bob settings (gear) > General > confirm the team is `ibm-skillsbuild-ell` and Bobcoins are shown. Open the chat panel; keep **Auto-approve for Execute off** at first.
3. Terminal: `pip install -r requirements.txt && python -m pytest -q`. You should see `68 passed`. The suite spans `tests/test_robustness.py`, `tests/test_classifier.py`, `tests/test_llm_agent.py`, and `tests/test_llm_agent_extra.py` (plus `test_engine.py` and `test_workspace.py`).

## B. Prompts, in order (Agent mode unless stated)
| # | Mode | Paste | You should see |
|---|---|---|---|
| 1 | Ask | `Explain what this project does and how src/engine.py reaches a decision. Use @AGENTS.md and @src/engine.py.` | Summary of outcomes and the cost formula. Task 1 for screenshots. |
| 2 | Agent | `Run the tests. Then add a test that a batch with moisture 26% never gets biochar, and show me the result.` | New test passes. |
| 3 | Plan | `Plan how to add an Arabic/English label toggle to app/dashboard.py without touching src/engine.py.` | A step plan, no code changes. |
| 4 | Agent | `Implement the plan, keep all numbers coming from src/engine.py, then run streamlit and check the page loads.` | Dashboard toggle works; tests still pass. |
| 5 | Agent | `Create a skill in .bob/skills/palm-decision-review/SKILL.md that reviews any change for hard-coded prices, broken regression against data/decisions.csv, and missing tests.` | A SKILL.md; enable "Always allow skills" (Advanced mode). |
| 6 | Agent | `Use the skill to review my last change, then write a commit message.` | Review notes + commit message. |
| 7 | Agent | `Add src/classifier.py support for a real model: load models/palm_cnn.pt if present, same return shape as the stub, otherwise fall back to the stub and say so. Do not claim accuracy.` | Code with fallback; stub test still passes. |
| 8 | Agent | `Generate wxo/tools/decide_batch.py exposing src/tools.decide_batch with the @tool decorator and a docstring, plus wxo/requirements.txt.` | Orchestrate tool file. |
Custom mode (optional, https://bob.ibm.com/docs/ide/getting-started/tutorials/add-bob-capabilities): create `operator-agent` that can read/edit only `src/agent.py` and `docs/`.

## C. watsonx Orchestrate (optional, "highly advised" in the challenge doc, optional in the guide)
Needs the IBM Cloud invite for your team account (guide p.10, 28-31): request the team account in the participant portal, accept the email, switch to the `watsonx` account, Resource list > AI/ML > `watsonx-Challenge Orchestrate` > Launch.
Docs I checked: https://developer.watson-orchestrate.ibm.com/tools/create_tool (Python tools use `from ibm_watsonx_orchestrate.agent_builder.tools import tool`, import with `orchestrate tools import -k python -f file.py -r requirements.txt`; agents import with `orchestrate agents import -f agent.yaml`). There is also a Bob skill, `wxo-builder`, in the ADK repo (https://github.com/IBM/ibm-watsonx-orchestrate-adk).
Steps: `pip install ibm-watsonx-orchestrate`; make one file per tool wrapping `src/tools.py` (docs recommend one `@tool` per file); import; create agent YAML whose instructions say: ask for missing inputs, call tools, never compute numbers, never dispatch without confirmation. **watsonx Orchestrate is NOT integrated or tested in this project.** `wxo/tools/decide_batch.py` is an untested `@tool` wrapper stub only. Keep the Streamlit demo as the primary path.

> **Simulation note:** `src/classifier.py` and `src/sensors.py` are both CSV-lookup simulations — no trained model or hardware sensor exists. `src/llm_agent.py` runs with a rule-based stub (`_rule_based_stub`) unless a real `llm_fn` callable is supplied to `LLMAgent`.

## D. Evidence checklist (each member)
- [ ] Each member uses Bob IDE on the hackathon account for at least 2 tasks.
- [ ] For every task: Tasks list > click task > screenshot the summary (Task Id, Workspace, Tokens, API Cost).
- [ ] Save as `bob_sessions/<name>_task<N>.png`; Bob's task export button can also save a report.
- [ ] Commit the folder; confirm it is in the repo you submit. Watch Bobcoins (150 each, no top-up).
