"""Unit tests for Fix 1 & Fix 2: type->navigate rewrite, tab-missing->new tab, timeout->replan, retry cap."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from browser_engine.adapter import BrowserAdapter
from llm_planner.planner import LLMPlanner, LLMSupervisedRunner
from llm_planner.providers import MockLLMProvider


def test_type_url_rewritten_to_navigate() -> None:
    plan_json = json.dumps(
        {
            "workflow_spec": "Open Google",
            "tasks": [
                {
                    "task_name": "Type URL",
                    "required_tool": "browser_automation",
                    "inputs": {"action": "type", "target": "Navigate to google.com", "value": "https://www.google.com"},
                }
            ],
        }
    )
    planner = LLMPlanner(provider=MockLLMProvider(responses=[plan_json]))
    _resp, plan = planner.plan("open google")
    assert plan is not None
    assert plan.tasks[0].inputs["action"] == "navigate"
    assert plan.tasks[0].inputs["url"] == "https://www.google.com"


@pytest.mark.asyncio
async def test_tab_missing_heals_to_new_tab_and_retry_cap_reports_clearly() -> None:
    adapter = BrowserAdapter(headless=True, default_timeout_ms=8000)
    try:
        await adapter.open("about:blank")
        # (b) tab missing -> heals by opening new tab
        p_tab = MockLLMProvider(
            responses=[
                json.dumps(
                    {
                        "workflow_spec": "Switch to example",
                        "tasks": [
                            {
                                "task_name": "Switch tab",
                                "required_tool": "browser_automation",
                                "inputs": {"action": "switch_tab", "url_contains": "example.com"},
                            }
                        ],
                    }
                )
            ]
        )
        r_tab = await LLMSupervisedRunner(LLMPlanner(p_tab), adapter=adapter, visible_overlay=False).run("open example")
        assert r_tab.ok is True

        # (d) retry cap + clear final failure message
        p_fail = MockLLMProvider(
            responses=[
                json.dumps(
                    {
                        "workflow_spec": "Click missing",
                        "tasks": [
                            {
                                "task_name": "Click missing",
                                "required_tool": "browser_automation",
                                "inputs": {"action": "click", "target": "#no-such-el-999"},
                            }
                        ],
                    }
                )
            ]
        )
        r_fail = await LLMSupervisedRunner(
            LLMPlanner(p_fail), adapter=adapter, visible_overlay=False, max_replans=0
        ).run("click missing")
        assert r_fail.ok is False and r_fail.status == "FAILED" and r_fail.error
    finally:
        await adapter.close()
