# Project context for IBM Bob
Decision support for palm-residue collection sites (AI Experiential Learning Lab, Track 2 Logistics Optimization).
- All numbers in data/*.csv and config.json are ILLUSTRATIVE placeholders. Never hard-code prices, yields or costs in Python.
- Numerical decisions live ONLY in src/engine.py (deterministic, tested). Agents/LLMs call src/tools.py and never compute values themselves.
- Regression: tests/test_engine.py must keep matching data/decisions.csv (153 not shipped, total SAR 79,592).
- Never dispatch automatically; operator confirmation is required (src/audit.py).
- Run `python -m pytest -q` after every change.
