"""Extra tests for review findings.

(a) tools.classify_image("B0008") returns source and dominant_class.
(b) classify_image with an unknown batch_id returns an error dict, not an exception.
(c) LLMAgent._dispatch_tool rejects "classify_image" as an unknown tool.
(d) LLMAgent() with no llm_fn: a complete SHIP batch gives a PROPOSE-style reply
    and an uneconomical batch (B0003) gives a HOLD-style reply; neither calls
    confirm_dispatch.
"""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import tools                          # noqa: E402
from src.llm_agent import LLMAgent             # noqa: E402


# ---------------------------------------------------------------------------
# (a) classify_image("B0008") returns source and dominant_class
# ---------------------------------------------------------------------------

class TestClassifyImageKnownBatch:
    def test_returns_source(self):
        result = tools.classify_image("B0008")
        assert "source" in result, f"'source' key missing from result: {result}"

    def test_returns_dominant_class(self):
        result = tools.classify_image("B0008")
        assert "dominant_class" in result, f"'dominant_class' key missing from result: {result}"

    def test_no_error_key(self):
        result = tools.classify_image("B0008")
        assert "error" not in result, f"Unexpected error for known batch: {result}"


# ---------------------------------------------------------------------------
# (b) classify_image with an unknown batch_id returns an error dict, not an exception
# ---------------------------------------------------------------------------

class TestClassifyImageUnknownBatch:
    def test_returns_dict_not_exception(self):
        # Must not raise — must return a dict
        result = tools.classify_image("UNKNOWN_BATCH_XYZ")
        assert isinstance(result, dict), f"Expected dict, got {type(result)}"

    def test_error_key_present(self):
        result = tools.classify_image("UNKNOWN_BATCH_XYZ")
        assert "error" in result, f"'error' key missing from result: {result}"

    def test_no_dominant_class_on_error(self):
        result = tools.classify_image("UNKNOWN_BATCH_XYZ")
        # A valid classification result must not appear alongside an error
        assert "dominant_class" not in result


# ---------------------------------------------------------------------------
# (c) LLMAgent._dispatch_tool rejects "classify_image" as an unknown tool
# ---------------------------------------------------------------------------

class TestDispatchRejectsClassifyImage:
    """classify_image is an app-layer step and must NOT be callable via the LLM tool
    dispatcher even though it exists in src/tools.py."""

    def test_classify_image_not_in_allowed_tools(self):
        agent = LLMAgent()
        result = agent._dispatch_tool("classify_image", {"batch_id": "B0008"})
        assert result == {"error": "unknown tool"}, (
            f"Expected {{'error': 'unknown tool'}}, got {result!r}"
        )

    def test_classify_image_dispatch_does_not_raise(self):
        agent = LLMAgent()
        # Must return a dict, never raise
        result = agent._dispatch_tool("classify_image", {"batch_id": "B0008"})
        assert isinstance(result, dict)


# ---------------------------------------------------------------------------
# (d) LLMAgent() with no llm_fn: rule-based stub behaviour
# ---------------------------------------------------------------------------

# B0008 → SHIP / PROPOSE (compost to Madinah, net 708 SAR)
_B0008_FIELDS = {
    "batch_id": "B0008",
    "date": "2026-07-20",
    "region": "Madinah",
    "weight_t": 11.0,
    "moisture_pct": 39.9,
    "fiber_length_cm": 7.8,
    "contamination_pct": 4.0,
    "composition": {"frond": 0.1, "rachis": 12.9, "leaflet": 84.8, "fiber": 1.6, "seed": 0.6},
    "composition_source": "verified",
}

# B0003 → leave_or_local_use (HOLD — Hail, moisture 44.1%, low weight 4.8 t, uneconomical)
_B0003_FIELDS = {
    "batch_id": "B0003",
    "date": "2026-04-07",
    "region": "Hail",
    "weight_t": 4.8,
    "moisture_pct": 44.1,
    "fiber_length_cm": 9.3,
    "contamination_pct": 4.4,
    "composition": {"frond": 24.7, "rachis": 67.0, "leaflet": 1.7, "fiber": 1.3, "seed": 5.3},
    "composition_source": "verified",
}


class TestRuleBasedStubNoLlmFn:
    """With no llm_fn, the agent uses _rule_based_stub which calls run_turn()."""

    def test_ship_batch_gives_propose_style_reply(self):
        agent = LLMAgent()  # no llm_fn
        reply = agent.chat(json.dumps(_B0008_FIELDS))
        lower = reply.lower()
        # PROPOSE path ends with "Please confirm to proceed."
        assert "confirm" in lower or "ship" in lower or "compost" in lower, (
            f"Expected PROPOSE-style reply mentioning confirm/ship/compost, got: {reply!r}"
        )

    def test_hold_batch_gives_hold_style_reply(self):
        agent = LLMAgent()  # no llm_fn
        reply = agent.chat(json.dumps(_B0003_FIELDS))
        # HOLD path: reply is result["summary"] — does not say "confirm to proceed"
        assert "confirm to proceed" not in reply.lower(), (
            f"HOLD batch must not prompt for confirmation, got: {reply!r}"
        )
        # The reply must be non-empty
        assert reply.strip(), "HOLD reply must not be empty"

    def test_ship_batch_does_not_call_confirm_dispatch(self):
        agent = LLMAgent()
        with patch("src.tools.confirm_dispatch") as mock_cd:
            agent.chat(json.dumps(_B0008_FIELDS))
        mock_cd.assert_not_called()

    def test_hold_batch_does_not_call_confirm_dispatch(self):
        agent = LLMAgent()
        with patch("src.tools.confirm_dispatch") as mock_cd:
            agent.chat(json.dumps(_B0003_FIELDS))
        mock_cd.assert_not_called()
