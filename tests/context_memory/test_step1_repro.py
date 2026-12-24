import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from browser_engine import BrowserAdapter
from llm_planner import LLMPlanner, LLMSupervisedRunner, MockLLMProvider


@pytest.mark.asyncio
async def test_step1_stateless_call_loses_context_without_context_manager():
    """Verifies K-1 diagnosis: calling bare LLMPlanner.plan(goal) without context/perception omits URL, tabs, and history."""
    recorded_prompts: list[str] = []

    def _responder(_sys: str, usr: str, _img: str | None) -> str:
        recorded_prompts.append(usr)
        return json.dumps({
            "status": "clarifying",
            "question": "Missing active tab and session context.",
            "options": ["Current page"],
        })

    planner = LLMPlanner(provider=MockLLMProvider(responder=_responder))
    resp, plan = planner.plan(goal="type something related to ML")
    assert plan is None
    assert resp.status == "clarifying"
    assert recorded_prompts == ["User Goal: type something related to ML"]
