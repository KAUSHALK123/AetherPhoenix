import json
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.agents.planner.agent import PlannerAgent
from app.core.config import settings
from browser_engine import BrowserAdapter
from llm_planner import (
    GoalInputLayer,
    LLMPlanner,
    LLMSupervisedRunner,
    MockLLMProvider,
    MockSTTProvider,
    PlanSchemaValidationError,
    build_tool_catalog,
)
from llm_planner.demo_fix1 import run_5_task_comparison, start_demo_server
from shared.contracts.planner import PlannerOutput, PlannerRequest
from vision import perceive_page


def test_input_layer_text_and_voice_confirm_edit(tmp_path):
    audio = tmp_path / "cmd.wav"
    audio.write_bytes(b"RIFFmock")

    stt = MockSTTProvider(default_transcript="open exampel dot com")
    inp = GoalInputLayer(stt_provider=stt)

    # Without confirm callback, voice transcript stays unconfirmed for user review
    pending = inp.from_voice(str(audio))
    assert pending.raw_transcript == "open exampel dot com"
    assert pending.confirmed is False

    # User edits transcript before confirming execution
    edited = inp.from_voice(str(audio), confirm_fn=lambda tr: tr.replace("exampel dot com", "example.com"))
    assert edited.confirmed is True
    assert edited.was_edited is True
    assert edited.confirmed_goal == "open example.com"

    txt = inp.from_text("Open https://example.com")
    assert txt.confirmed is True and txt.source == "text"


def test_llm_planner_schema_validation_reject_and_retry():
    bad_then_good = MockLLMProvider(
        responses=[
            "not even json",
            json.dumps({"workflow_spec": "bad", "tasks": [{"task_name": "Missing tool", "task_type": "LEAF", "required_tool": "unknown_tool"}]}),
            json.dumps(
                {
                    "workflow_spec": "Open example.com",
                    "tasks": [
                        {
                            "task_id": "t1",
                            "task_name": "Open page",
                            "task_type": "LEAF",
                            "required_tool": "browser_automation",
                            "category": "BROWSER",
                            "inputs": {"action": "open", "url": "https://example.com"},
                        }
                    ],
                }
            ),
        ]
    )
    planner = LLMPlanner(provider=bad_then_good, max_schema_retries=3)
    resp, plan = planner.plan("Open example.com")
    assert resp.status == "ready"
    assert isinstance(plan, PlannerOutput)
    assert len(bad_then_good.calls) == 3  # Two invalid outputs rejected + retried

    # Exhausting retries raises PlanSchemaValidationError cleanly
    always_bad = MockLLMProvider(responses=["{}", "{}", "{}"])
    with pytest.raises(PlanSchemaValidationError):
        LLMPlanner(provider=always_bad, max_schema_retries=3).plan("Broken output")


def test_llm_planner_clarifying_and_mode_flag(monkeypatch):
    # Legacy default restores exact old behaviour
    orig = settings.PLANNER_MODE
    try:
        settings.PLANNER_MODE = "legacy"
        pa = PlannerAgent()
        res_legacy = pa.process_request(PlannerRequest(session_id=str(uuid.uuid4()), message="open https://example.com"))
        assert res_legacy.status == "ready"

        # LLM clarifying mode
        mock_prov = MockLLMProvider(
            responses=[
                json.dumps(
                    {
                        "status": "clarifying",
                        "question": "Which site or report should I open?",
                        "options": ["example.com", "github.com"],
                    }
                )
            ]
        )
        import llm_planner

        monkeypatch.setattr(llm_planner, "build_llm_provider", lambda *a, **kw: mock_prov)
        settings.PLANNER_MODE = "llm"
        res_llm = pa.process_request(PlannerRequest(session_id=str(uuid.uuid4()), message="open the page"))
        assert res_llm.status == "clarifying"
        assert "Which site" in (res_llm.reply or "")
        assert res_llm.options == ["example.com", "github.com"]
    finally:
        settings.PLANNER_MODE = orig


@pytest.mark.asyncio
async def test_som_perception_canvas_and_vision_fallback(tmp_path):
    srv, base_url = start_demo_server()
    adapter = BrowserAdapter(headless=True)
    vision_prov = MockLLMProvider(responses=["Mark [2] is an unlabeled square icon button next to the canvas."])
    try:
        await adapter.open(f"{base_url}/canvas_widget")
        snap = await perceive_page(adapter.page, output_dir=tmp_path, llm_provider=vision_prov, goal="click icon button")
        assert snap.has_canvas is True
        assert snap.unlabeled_interactive_count >= 1
        assert snap.needs_vision_fallback is True
        assert Path(snap.som_screenshot_path or "").exists()
        assert len(snap.marks) >= 1
        assert len(vision_prov.calls) == 1
        assert vision_prov.calls[0]["image_path"] == snap.som_screenshot_path
    finally:
        await adapter.close()
        srv.shutdown()
        srv.server_close()


@pytest.mark.asyncio
async def test_safety_gate_and_supervisor_healing_replan():
    srv, base_url = start_demo_server()
    adapter = BrowserAdapter(headless=True, default_timeout_ms=2000)
    try:
        # 1. Safety gate blocks unconfirmed irreversible 'Submit Order'
        submit_plan = json.dumps(
            {
                "workflow_spec": "Submit form",
                "tasks": [
                    {"task_id": "1", "task_name": "Open form", "required_tool": "browser_automation", "category": "BROWSER",
                     "inputs": {"action": "open", "url": f"{base_url}/form"}},
                    {"task_id": "2", "task_name": "Submit Order", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["1"], "risk_level": "HIGH",
                     "inputs": {"action": "click", "target": "Submit Order"}},
                ],
            }
        )
        blocked = await LLMSupervisedRunner(
            planner=LLMPlanner(MockLLMProvider([submit_plan])),
            adapter=adapter,
            confirm_fn=lambda _t, _d: False,
        ).run("submit form")
        assert blocked.ok is False and blocked.status == "CONFIRMATION_REQUIRED"

        # 2. Supervisor post-condition failure triggers Healing -> LLM replan -> success
        wrong_plan = json.dumps(
            {
                "workflow_spec": "Wrong selector first",
                "tasks": [
                    {"task_id": "1", "task_name": "Open portal", "required_tool": "browser_automation", "category": "BROWSER",
                     "inputs": {"action": "open", "url": f"{base_url}/"}},
                    {"task_id": "2", "task_name": "Click bogus link", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["1"],
                     "inputs": {"action": "click", "target": "NonExistentButton123"}},
                ],
            }
        )
        replan_json = json.dumps(
            {
                "workflow_spec": "Recovered navigation",
                "tasks": [
                    {"task_id": "3", "task_name": "Type search", "required_tool": "browser_automation", "category": "BROWSER",
                     "inputs": {"action": "type", "target": "Search query", "value": "phoenix"}},
                    {"task_id": "4", "task_name": "Click Search", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["3"],
                     "inputs": {"action": "click", "target": "Search", "post_condition": {"url_contains": "/results"}}},
                ],
            }
        )
        healed = await LLMSupervisedRunner(
            planner=LLMPlanner(MockLLMProvider([wrong_plan, replan_json])),
            adapter=adapter,
        ).run("search phoenix")
        assert healed.ok is True
        assert healed.replan_count == 1
        assert "/results" in healed.url
    finally:
        await adapter.close()
        srv.shutdown()
        srv.server_close()


@pytest.mark.asyncio
async def test_5_real_tasks_legacy_vs_llm_comparison():
    res = await run_5_task_comparison(live_llm=False)
    llm_score = sum(res["llm_planner"].values())
    legacy_score = sum(res["legacy"].values())
    assert llm_score == 5, f"Expected 5/5 for Fix 1 LLM planner, got: {res}"
    assert llm_score > legacy_score
