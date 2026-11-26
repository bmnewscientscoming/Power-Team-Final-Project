# NOTE: watsonx Orchestrate is not integrated or tested in this milestone.
# This file is the @tool wrapper described in docs/BOB_GUIDE.md prompt 8.
# To register:  orchestrate tools import -k python -f wxo/tools/decide_batch.py -r wxo/requirements.txt
# Docs: https://developer.watson-orchestrate.ibm.com/tools/create_tool

from ibm_watsonx_orchestrate.agent_builder.tools import tool

from src.tools import decide_batch as _decide_batch


@tool
def decide_batch(batch: dict) -> dict:
    """Full decision with outcome, top 3 options and reasons.

    Writes an audit record. NEVER dispatches. The LLM must call
    confirm_dispatch separately after explicit operator confirmation.

    Args:
        batch: Palm residue batch descriptor (region, weight_t, moisture_pct,
               fiber_length_cm, contamination_pct, composition, batch_id, date).

    Returns:
        dict with keys: outcome, headline, top_options, reasons,
        review_reasons, record_id, illustrative.
    """
    return _decide_batch(batch)
