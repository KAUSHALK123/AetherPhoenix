"""Bug 5 Brain Loop + 5-Run End-to-End Verification Suite (Bugs 1-5)."""

from __future__ import annotations

import asyncio
import http.server
import json
import socketserver
import statistics
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aetherphoenix.context_manager import ContextManager
from aetherphoenix.scope_resolver import LLMScopeResolver
from api.server import OverlayAPIService
from browser_engine.adapter import BrowserAdapter
from llm_planner.execution_controller import ExecutionController
from llm_planner.planner import LLMPlanner, LLMSupervisedRunner
from llm_planner.providers import MockLLMProvider


YOUTUBE_APP_HTML = """<!doctype html>
<html>
<head><title>YouTube</title>
<style>
  body { margin: 0; font-family: Arial, sans-serif; height: 2200px; }
  header { position: sticky; top: 0; background: #fff; padding: 12px 16px; border-bottom: 1px solid #ddd; display: flex; gap: 8px; z-index: 10; }
  input[type="text"] { width: 320px; padding: 8px; font-size: 14px; }
  .grid { padding: 16px; }
  ytd-video-renderer { display: block; border: 1px solid #e0e0e0; margin-bottom: 24px; padding: 16px; height: 200px; border-radius: 8px; }
  #player-banner { padding: 12px 16px; background: #f3f7ff; font-weight: bold; }
</style>
</head>
<body>
  <header>
    <input id="search-input" type="text" aria-label="Search" placeholder="Search YouTube" />
    <button id="search-btn" aria-label="Search">Search</button>
    <button id="delete-history-btn" aria-label="Delete Watch History">Delete Watch History</button>
  </header>
  <div id="player-banner">Home Feed</div>
  <div id="results" class="grid">
    <ytd-video-renderer>
      <h3><a id="video-title" href="#vid1" onclick="document.getElementById('player-banner').innerText='Playing #1 Intro to Python';">Intro to Python</a></h3>
      <div id="channel-name"><a href="#ch1">CodeBasics</a></div>
    </ytd-video-renderer>
    <ytd-video-renderer>
      <h3><a id="video-title" href="#vid2" onclick="document.getElementById('player-banner').innerText='Playing #2 Machine Learning Full Course';">Machine Learning Full Course</a></h3>
      <div id="channel-name"><a href="#ch2">ML Academy</a></div>
    </ytd-video-renderer>
    <ytd-video-renderer>
      <h3><a id="video-title" href="#vid3" onclick="document.getElementById('player-banner').innerText='Playing #3 Neural Networks Visually';">Neural Networks Visually</a></h3>
      <div id="channel-name"><a href="#ch3">DeepLab</a></div>
    </ytd-video-renderer>
  </div>
  <script>
    document.getElementById('search-btn').addEventListener('click', () => {
      const q = document.getElementById('search-input').value || '';
      document.title = q + ' - YouTube';
      document.getElementById('player-banner').innerText = 'Search Results for: ' + q;
    });
  </script>
</body>
</html>
"""


@pytest.fixture()
def yt_server(tmp_path: Path):
    (tmp_path / "youtube").mkdir(exist_ok=True)
    (tmp_path / "youtube" / "index.html").write_text(YOUTUBE_APP_HTML, encoding="utf-8")

    class _Quiet(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, directory=str(tmp_path), **kwargs)

        def log_message(self, format: str, *args: Any) -> None:
            pass

    httpd = socketserver.TCPServer(("127.0.0.1", 0), _Quiet)
    port = httpd.server_address[1]
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    try:
        yield f"http://127.0.0.1:{port}/youtube/index.html"
    finally:
        httpd.shutdown()
        httpd.server_close()


@pytest.mark.asyncio
async def test_bug5_brain_loop_fast_replan_cache_and_failure_overlay(tmp_path: Path, yt_server: str) -> None:
    emitted: list[dict[str, Any]] = []
    ctrl = ExecutionController(on_event=lambda ev: emitted.append(ev))

    def _responder(sys_p: str, usr_p: str, img: str | None) -> str:
        # First failing plan uses missing selector, triggering alternate replan on bigger model (use_fast=False)
        if "Observed Last Step Result / Error" in usr_p:
            return json.dumps(
                {
                    "action": "plan",
                    "workflow_spec": "Fallback click Search button",
                    "tasks": [
                        {
                            "task_id": "t2",
                            "task_name": "Click Search Fallback",
                            "description": "Click Search button via valid selector",
                            "task_type": "LEAF",
                            "required_tool": "browser_automation",
                            "inputs": {"action": "click", "target": "#search-btn"},
                        }
                    ],
                }
            )
        return json.dumps(
            {
                "action": "plan",
                "intent": "search_or_interact",
                "workflow_spec": "Try broken selector then heal",
                "tasks": [
                    {
                        "task_id": "t1",
                        "task_name": "Click Nonexistent",
                        "description": "Try missing selector",
                        "task_type": "LEAF",
                        "required_tool": "browser_automation",
                        "inputs": {"action": "click", "target": "#does-not-exist-xyz"},
                    }
                ],
            }
        )

    provider = MockLLMProvider(responder=_responder)
    adapter = BrowserAdapter(headless=True, default_timeout_ms=600)
    try:
        await adapter.open(yt_server)
        runner = LLMSupervisedRunner(
            planner=LLMPlanner(provider=provider),
            adapter=adapter,
            controller=ctrl,
            visible_overlay=True,
            cursor_wait_ms=10,
            max_replans=1,
        )
        # Verify snapshot caching: 2nd _observe_cached on unchanged DOM is a cache hit & faster
        s1 = await runner._observe_cached(adapter, str(tmp_path), "check cache")
        t_c0 = time.perf_counter()
        s2 = await runner._observe_cached(adapter, str(tmp_path), "check cache")
        cache_ms = (time.perf_counter() - t_c0) * 1000.0
        assert s1 is s2
        assert cache_ms < 50.0

        # Run recovery flow: initial predict uses use_fast=True & image_path=None; replan uses use_fast=False
        out = await runner.run("search something", som_dir=str(tmp_path))
        assert out.ok, f"Expected fallback replan success, got {out}"
        assert out.replan_count == 1
        assert len(provider.calls) >= 2
        assert provider.calls[0]["use_fast"] is True
        assert provider.calls[0]["image_path"] is None
        assert provider.calls[1]["use_fast"] is False
        assert any(e.get("type") == "plan" and e.get("intent") == "search_or_interact" for e in emitted)

        # Now verify hard failure emits visible error status (never silent)
        bad_provider = MockLLMProvider(
            responses=[
                json.dumps(
                    {
                        "action": "plan",
                        "workflow_spec": "Always fails",
                        "tasks": [
                            {
                                "task_id": "tx",
                                "task_name": "Broken Step",
                                "description": "Nonexistent target",
                                "task_type": "LEAF",
                                "required_tool": "browser_automation",
                                "inputs": {"action": "click", "target": "#definitely-missing-999"},
                            }
                        ],
                    }
                )
            ]
        )
        fail_runner = LLMSupervisedRunner(
            planner=LLMPlanner(provider=bad_provider),
            adapter=adapter,
            controller=ctrl,
            visible_overlay=False,
            max_replans=0,
        )
        fail_out = await fail_runner.run("break", som_dir=str(tmp_path))
        assert fail_out.status == "FAILED"
        assert any(e.get("type") == "status" and e.get("status") == "failed" and e.get("error") for e in emitted)
    finally:
        await adapter.close()


@pytest.mark.asyncio
async def test_real_5run_youtube_and_approval_suite(tmp_path: Path, yt_server: str) -> None:
    """Runs 5 full real Chromium + OverlayAPIService iterations of the 6-step scenario + <500ms approval check."""
    api = OverlayAPIService(memory_dir=tmp_path / "mem_api")
    approval_latencies_ms: list[float] = []
    decision_latencies_ms: list[float] = []
    safe_prompt_count = 0
    risky_prompt_count = 0
    run_passes = 0

    for run_idx in range(1, 6):
        adapter = BrowserAdapter(headless=True)
        cm = ContextManager()
        seen_events: list[dict[str, Any]] = []
        ctrl = ExecutionController(on_event=lambda ev: seen_events.append(ev))

        def _brain_mock(sys_p: str, usr_p: str, img: str | None) -> str:
            low = usr_p.lower()
            if "user goal: open youtube" in low:
                return json.dumps(
                    {
                        "action": "plan",
                        "intent": "open_site",
                        "workflow_spec": "Open YouTube",
                        "tasks": [
                            {
                                "task_id": "s1",
                                "task_name": "Open YouTube",
                                "description": "Navigate to YouTube",
                                "task_type": "LEAF",
                                "required_tool": "browser_automation",
                                "inputs": {"action": "open", "url": yt_server},
                            }
                        ],
                    }
                )
            if 'user goal: search "machine learning"' in low:
                return json.dumps(
                    {
                        "action": "plan",
                        "intent": "search_in_page",
                        "workflow_spec": "Search ML in page",
                        "tasks": [
                            {
                                "task_id": "s2a",
                                "task_name": "Type query",
                                "description": "Type machine learning into search input",
                                "task_type": "LEAF",
                                "required_tool": "browser_automation",
                                "inputs": {"action": "type", "target": "#search-input", "text": "machine learning"},
                            },
                            {
                                "task_id": "s2b",
                                "task_name": "Submit search",
                                "description": "Press Enter to search",
                                "task_type": "LEAF",
                                "required_tool": "browser_automation",
                                "inputs": {"action": "click", "target": "#search-btn"},
                            },
                        ],
                    }
                )
            if "user goal: click the second video" in low:
                return json.dumps(
                    {
                        "action": "plan",
                        "intent": "open_result_ordinal",
                        "workflow_spec": "Click 2nd video",
                        "tasks": [
                            {
                                "task_id": "s3",
                                "task_name": "Click 2nd video",
                                "description": "Click second video card",
                                "task_type": "LEAF",
                                "required_tool": "browser_automation",
                                "inputs": {"action": "click", "target": "second video"},
                            }
                        ],
                    }
                )
            if "user goal: scroll down" in low:
                return json.dumps(
                    {
                        "action": "plan",
                        "intent": "scroll_page",
                        "workflow_spec": "Scroll down",
                        "tasks": [
                            {
                                "task_id": "s4",
                                "task_name": "Scroll down",
                                "description": "Scroll page down",
                                "task_type": "LEAF",
                                "required_tool": "browser_automation",
                                "inputs": {"action": "scroll", "direction": "down", "amount": 420},
                            }
                        ],
                    }
                )
            if "user goal: scroll up" in low:
                return json.dumps(
                    {
                        "action": "plan",
                        "intent": "scroll_page",
                        "workflow_spec": "Scroll up",
                        "tasks": [
                            {
                                "task_id": "s5",
                                "task_name": "Scroll up",
                                "description": "Scroll page up",
                                "task_type": "LEAF",
                                "required_tool": "browser_automation",
                                "inputs": {"action": "scroll", "direction": "up", "amount": 420},
                            }
                        ],
                    }
                )
            if "user goal: open the third video" in low:
                return json.dumps(
                    {
                        "action": "plan",
                        "intent": "open_result_ordinal",
                        "workflow_spec": "Open 3rd video",
                        "tasks": [
                            {
                                "task_id": "s6",
                                "task_name": "Open 3rd video",
                                "description": "Open third video card",
                                "task_type": "LEAF",
                                "required_tool": "browser_automation",
                                "inputs": {"action": "click", "target": "third video"},
                            }
                        ],
                    }
                )
            return json.dumps(
                {
                    "action": "plan",
                    "intent": "risky_delete",
                    "workflow_spec": "Delete history",
                    "tasks": [
                        {
                            "task_id": "s7",
                            "task_name": "Delete Watch History",
                            "description": "Click delete watch history",
                            "task_type": "LEAF",
                            "required_tool": "browser_automation",
                            "risk_level": "HIGH",
                            "inputs": {"action": "click", "target": "#delete-history-btn"},
                        }
                    ],
                }
            )

        scope_mock = MockLLMProvider(
            responder=lambda sp, up, im: json.dumps(
                {
                    "scope": "in_page",
                    "target_element_ref": "e1",
                    "concrete_query": "machine learning",
                    "reason": "Search inside active YouTube page",
                    "confidence": 0.95,
                }
            )
        )

        async def _confirm_ws_check(task: Any, sdec: Any) -> bool:
            nonlocal safe_prompt_count, risky_prompt_count
            if "delete" in (task.task_name or "").lower():
                risky_prompt_count += 1
            else:
                safe_prompt_count += 1
            # Verify OverlayAPIService non-blocking confirmation roundtrip < 500ms
            t_req = time.perf_counter()
            fut = asyncio.create_task(
                api.request_overlay_confirmation(task.task_name, sdec.reason, sdec.risk_level, timeout_s=5.0)
            )
            await asyncio.sleep(0.01)
            # Deliver approval immediately like Electron Approve button
            for cid, item in list(api.pending_confirmations.items()):
                cfut = item[0] if isinstance(item, tuple) else item
                if not cfut.done():
                    cfut.set_result(True)
            res = await fut
            approval_latencies_ms.append((time.perf_counter() - t_req) * 1000.0)
            return bool(res)

        try:
            runner = LLMSupervisedRunner(
                planner=LLMPlanner(provider=MockLLMProvider(responder=_brain_mock)),
                adapter=adapter,
                async_confirm_fn=_confirm_ws_check,
                controller=ctrl,
                visible_overlay=True,
                cursor_wait_ms=25,
                context_manager=cm,
                scope_resolver=LLMScopeResolver(provider=scope_mock),
            )
            goals = [
                "open YouTube",
                'search "machine learning"',
                "click the second video",
                "scroll down",
                "scroll up",
                "open the third video",
            ]
            step_ok = True
            for g in goals:
                td0 = time.perf_counter()
                out = await runner.run(g, som_dir=str(tmp_path))
                decision_latencies_ms.append((time.perf_counter() - td0) * 1000.0)
                if not out.ok:
                    step_ok = False
                    break
                # Bug 1 cleanup check: SoM boxes removed after step, cursor present on interactive steps
                som_left = await adapter.page.evaluate(
                    "() => document.querySelectorAll('.phoenix-som-box').length"
                )
                assert som_left == 0, f"SoM boxes leaked after step '{g}'"
                if "click" in g or "third" in g:
                    has_cursor = await adapter.page.evaluate(
                        "() => Boolean(document.getElementById('__phoenix_agent_cursor__'))"
                    )
                    assert has_cursor

            assert step_ok
            assert "#vid3" in adapter.page.url
            # Risky confirmation latency verification (< 500ms)
            r_risky = await runner.run("delete watch history", som_dir=str(tmp_path))
            assert r_risky.ok
            run_passes += 1
        finally:
            await adapter.close()

    assert run_passes == 5
    assert safe_prompt_count == 0
    assert risky_prompt_count == 5
    p50_dec = statistics.median(decision_latencies_ms)
    p95_dec = sorted(decision_latencies_ms)[min(len(decision_latencies_ms) - 1, int(0.95 * len(decision_latencies_ms)))]
    p95_app = max(approval_latencies_ms)
    assert p50_dec < 1500.0, f"Expected p50 decision/step < 1500 ms, got {p50_dec:.2f}"
    assert p95_app < 500.0, f"Expected approval < 500 ms, got {p95_app:.2f}"

    summary_file = Path(__file__).resolve().parents[2] / "docs" / "bugfix_5run_metrics.json"
    summary_file.write_text(
        json.dumps(
            {
                "runs": run_passes,
                "steps_per_run": 6,
                "total_scenario_steps": len(decision_latencies_ms),
                "pass_rate": "5/5 (100%)",
                "decision_step_p50_ms": round(p50_dec, 2),
                "decision_step_p95_ms": round(p95_dec, 2),
                "approval_p50_ms": round(statistics.median(approval_latencies_ms), 2),
                "approval_p95_ms": round(p95_app, 2),
                "safe_prompts": safe_prompt_count,
                "risky_prompts": risky_prompt_count,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"5-RUN METRICS: p50_step={p50_dec:.2f}ms p95_step={p95_dec:.2f}ms approval_max={p95_app:.2f}ms")
