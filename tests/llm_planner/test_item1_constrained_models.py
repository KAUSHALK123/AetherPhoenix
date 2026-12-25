"""Unit tests for Item 1: model roles, constrained schema, and hallucinated-ref guard."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from browser_engine.models import ElementRef
from llm_planner.planner import LLMPlanner
from llm_planner.providers import MockLLMProvider, get_model_roles
from vision.som import PerceptionSnapshot


def test_hallucinated_ref_retries_then_clarifies() -> None:
    snap = PerceptionSnapshot(
        url="https://example.com",
        title="Example",
        refs={"e1": ElementRef(ref="e1", role="button", name="Submit", nth=0)},
    )
    bad_plan = json.dumps(
        {
            "workflow_spec": "Click hallucinated e42",
            "tasks": [
                {
                    "task_name": "Click e42",
                    "required_tool": "browser_automation",
                    "inputs": {"action": "click", "target": "e42"},
                }
            ],
        }
    )
    prov = MockLLMProvider(responses=[bad_plan, bad_plan, bad_plan])
    planner = LLMPlanner(provider=prov, max_schema_retries=2)
    resp, plan = planner.plan("Click that", perception=snap)
    assert resp.status == "clarifying"
    assert plan is None
    assert len(prov.calls) == 2


def test_get_model_roles_returns_all_four_roles() -> None:
    roles = get_model_roles()
    assert set(roles.keys()) == {"planner", "resolver", "fast_next_action", "vision"}
    assert roles["planner"]
    assert roles["fast_next_action"]
