import asyncio
import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from browser_engine import BrowserAdapter
from llm_planner import (
    ExecutionController,
    LLMPlanner,
    LLMSupervisedRunner,
    MockLLMProvider,
)
from llm_planner.demo_fix1 import start_demo_server
from vision import (
    animate_scroll_indicator,
    move_agent_cursor,
    perceive_page,
    render_live_som_boxes,
)


@pytest.mark.asyncio
async def test_c1_live_som_dom_boxes_and_chosen_highlight(tmp_path):
    srv, base_url = start_demo_server()
    adapter = BrowserAdapter(headless=True)
    try:
        await adapter.open(f"{base_url}/form")
        snap = await perceive_page(adapter.page, output_dir=tmp_path)
        assert len(snap.marks) >= 3

        target_mark = next(m for m in snap.marks if "Applicant Name" in m.name)
        assert target_mark.ref == "e1"
        rendered = await render_live_som_boxes(
            adapter.page, snap.marks, chosen_mark_id=target_mark.mark_id
        )
        assert rendered == len(snap.marks)

        # Verify actual DOM elements exist on the live page with amber chosen highlight
        box_count = await adapter.page.locator("#__phoenix_som_layer__ .phoenix-som-box").count()
        chosen_count = await adapter.page.locator("#__phoenix_som_layer__ .phoenix-som-box.chosen").count()
        chosen_txt = await adapter.page.locator("#__phoenix_som_layer__ .phoenix-som-box.chosen .phoenix-som-badge").inner_text()
        assert box_count == len(snap.marks)
        assert chosen_count == 1
        assert f"TARGET [{target_mark.mark_id}]" in chosen_txt

        # Capture visual evidence screenshot
        ev_png = tmp_path / "c1_live_som_overlay.png"
        await adapter.page.screenshot(path=str(ev_png))
        assert ev_png.exists() and ev_png.stat().st_size > 1000
    finally:
        await adapter.close()
        srv.shutdown()
        srv.server_close()


@pytest.mark.asyncio
async def test_d1_visible_cursor_ripple_and_smooth_scroll(tmp_path):
    srv, base_url = start_demo_server()
    adapter = BrowserAdapter(headless=True)
    try:
        await adapter.open(f"{base_url}/form")
        await adapter.page.set_content(
            """<!doctype html><html><body style="height:2000px;">
            <button id="b" style="margin:60px;" onclick="this.innerText='CLICKED'">Click Me</button>
            </body></html>"""
        )
        box = await adapter.page.locator("#b").bounding_box()
        assert box is not None
        res = await move_agent_cursor(
            adapter.page,
            box["x"] + box["width"] / 2,
            box["y"] + box["height"] / 2,
            label="click: Click Me",
            trigger_ripple=True,
            wait_ms=80,
        )
        assert res["label"] == "click: Click Me"
        assert await adapter.page.locator("#__phoenix_agent_cursor__").count() == 1
        assert await adapter.page.locator("#__phoenix_action_badge__").inner_text() == "click: Click Me"
        assert await adapter.page.locator(".phoenix-click-ripple").count() >= 1

        await animate_scroll_indicator(adapter.page, direction="down", amount=350)
        scroll_y = await adapter.page.evaluate("() => window.scrollY")
        assert scroll_y > 0
    finally:
        await adapter.close()
        srv.shutdown()
        srv.server_close()


@pytest.mark.asyncio
async def test_d2_d3_a2_b2_action_log_pause_stop_and_redirect(tmp_path):
    srv, base_url = start_demo_server()
    adapter = BrowserAdapter(headless=True, default_timeout_ms=2000)
    try:
        events: list[dict] = []
        ctrl = ExecutionController(on_event=lambda e: events.append(e))

        plan1 = json.dumps(
            {
                "workflow_spec": "Long search plan",
                "tasks": [
                    {"task_id": "1", "task_name": "Open portal", "required_tool": "browser_automation", "category": "BROWSER",
                     "inputs": {"action": "open", "url": f"{base_url}/"}},
                    {"task_id": "2", "task_name": "Type query", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["1"],
                     "inputs": {"action": "type", "target": "Search query", "value": "phoenix"}},
                    {"task_id": "3", "task_name": "Click Search", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["2"],
                     "inputs": {"action": "click", "target": "Search"}},
                ],
            }
        )
        redirect_plan = json.dumps(
            {
                "workflow_spec": "Redirected to form",
                "tasks": [
                    {"task_id": "r1", "task_name": "Open form instead", "required_tool": "browser_automation", "category": "BROWSER",
                     "inputs": {"action": "open", "url": f"{base_url}/form", "post_condition": {"url_contains": "/form"}}},
                ],
            }
        )

        # 1. Test Pause -> Resume -> Complete + B-2 / D-2 plan summary & action_log
        runner1 = LLMSupervisedRunner(
            LLMPlanner(MockLLMProvider([plan1])),
            adapter=adapter,
            controller=ctrl,
            visible_overlay=True,
            cursor_wait_ms=20,
        )

        async def _pause_then_resume():
            await asyncio.sleep(0.25)
            ctrl.pause()
            await asyncio.sleep(0.25)
            assert ctrl.status == "paused"
            ctrl.resume()

        res1, _ = await asyncio.gather(runner1.run("search phoenix", som_dir=str(tmp_path)), _pause_then_resume())
        assert res1.ok is True
        assert len(ctrl.plan_summary) == 3  # B-2
        assert len(res1.action_log) == 3    # D-2
        assert all({"step", "action", "target", "tool", "result"} <= set(e.keys()) for e in res1.action_log)

        # 2. Test Emergency Stop (< 500 ms budget, D-3 / I-4)
        ctrl.reset()
        runner2 = LLMSupervisedRunner(
            LLMPlanner(MockLLMProvider([plan1])),
            adapter=adapter,
            controller=ctrl,
            visible_overlay=True,
            cursor_wait_ms=20,
        )

        async def _stop_soon():
            while len(ctrl.action_log) < 1:
                await asyncio.sleep(0.02)
            ctrl.stop()

        res2, _ = await asyncio.gather(runner2.run("search phoenix"), _stop_soon())
        assert res2.ok is False and res2.status == "STOPPED"
        assert res2.stop_halt_ms is not None and res2.stop_halt_ms < 500.0

        # 3. Test Mid-task Interrupt + Redirect Replan (A-2)
        ctrl.reset()
        runner3 = LLMSupervisedRunner(
            LLMPlanner(MockLLMProvider([plan1, redirect_plan])),
            adapter=adapter,
            controller=ctrl,
            visible_overlay=True,
            cursor_wait_ms=20,
        )

        async def _redirect_soon():
            while len(ctrl.action_log) < 1:
                await asyncio.sleep(0.02)
            ctrl.interrupt("no, open the form instead")

        res3, _ = await asyncio.gather(runner3.run("search phoenix"), _redirect_soon())
        assert res3.ok is True
        assert res3.replan_count >= 1
        assert "/form" in res3.url
    finally:
        await adapter.close()
        srv.shutdown()
        srv.server_close()
