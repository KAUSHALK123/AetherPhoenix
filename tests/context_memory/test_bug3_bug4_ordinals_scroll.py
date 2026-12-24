"""Verification tests for Bug 3 (ordinal & result-item resolution) and Bug 4 (wheel scroll & container re-snapshot)."""

from __future__ import annotations

import functools
import http.server
import json
import socketserver
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aetherphoenix.context_manager import ContextManager
from browser_engine.adapter import BrowserAdapter
from llm_planner.planner import LLMPlanner, LLMSupervisedRunner
from llm_planner.providers import MockLLMProvider
from vision.som import perceive_page


YOUTUBE_RESULTS_HTML = """<!doctype html>
<html>
<head><title>machine learning - YouTube</title>
<style>
  body { margin: 0; font-family: sans-serif; height: 2200px; }
  .topbar { height: 60px; padding: 12px; background: #eee; }
  .card { height: 220px; border: 1px solid #ddd; margin: 16px; padding: 12px; }
  #inner-feed { height: 180px; overflow-y: auto; border: 2px solid #888; margin: 16px; padding: 8px; }
  .feed-row { height: 80px; border-bottom: 1px solid #ccc; }
  #bottom-marker { margin-top: 100px; padding: 20px; background: #def; }
</style>
</head>
<body>
  <div class="topbar">
    <input id="search" aria-label="Search" placeholder="Search" />
    <button id="search-btn" aria-label="Search">Search</button>
  </div>
  <div id="results">
    <ytd-video-renderer class="card">
      <h3><a id="video-title" href="#vid1">Intro to Python</a></h3>
      <div id="channel-name"><a href="#ch1">CodeBasics</a></div>
    </ytd-video-renderer>
    <ytd-video-renderer class="card">
      <h3><a id="video-title" href="#vid2">Neural Networks From Scratch</a></h3>
      <div id="channel-name"><a href="#ch2">ML Explained</a></div>
    </ytd-video-renderer>
    <ytd-video-renderer class="card">
      <h3><a id="video-title" href="#vid3">Transformers Deep Dive</a></h3>
      <div id="channel-name"><a href="#ch3">AI Academy</a></div>
    </ytd-video-renderer>
  </div>
  <div id="inner-feed">
    <div class="feed-row">Feed Item 1</div>
    <div class="feed-row">Feed Item 2</div>
    <div class="feed-row">Feed Item 3</div>
    <div class="feed-row">Feed Item 4</div>
    <div class="feed-row">Feed Target Found</div>
  </div>
  <div id="bottom-marker">Page Footer Reached</div>
</body>
</html>
"""

WINDOW_SCROLL_HTML = """<!doctype html><html><body style="height:2600px;margin:0">
<div style="height:100px">Top Header</div>
<div style="margin-top:1100px" id="target-box">Section Target Visible</div>
<div style="margin-top:1100px" id="end-box">Bottom Footer</div>
</body></html>"""

INNER_FEED_HTML = """<!doctype html><html><body style="margin:0;overflow:hidden;height:400px">
<div id="feed" style="height:180px;width:500px;overflow-y:auto;border:1px solid #000">
  <div style="height:250px">Feed Top</div>
  <div style="height:250px">Feed Middle</div>
  <div style="height:250px">Feed End</div>
</div></body></html>"""


@pytest.fixture()
def html_server(tmp_path: Path):
    (tmp_path / "youtube.html").write_text(YOUTUBE_RESULTS_HTML, encoding="utf-8")
    (tmp_path / "window_scroll.html").write_text(WINDOW_SCROLL_HTML, encoding="utf-8")
    (tmp_path / "inner_feed.html").write_text(INNER_FEED_HTML, encoding="utf-8")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))

    class _QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(tmp_path), **kwargs)

        def log_message(self, format, *args):
            pass

    del handler
    httpd = socketserver.TCPServer(("127.0.0.1", 0), _QuietHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        httpd.shutdown()
        httpd.server_close()


@pytest.mark.asyncio
async def test_bug3_youtube_ordinals_topic_and_back_navigation(tmp_path: Path, html_server: str) -> None:
    adapter = BrowserAdapter(headless=True)
    try:
        await adapter.open(f"{html_server}/youtube.html")
        perc = await perceive_page(adapter.page)
        assert len(perc.result_items) >= 3
        assert perc.result_items[1]["index"] == 2
        assert "Neural Networks" in perc.result_items[1]["title"]

        cm = ContextManager()
        cm.update_browser_state(active_url=adapter.page.url, active_title=await adapter.page.title())
        cm.update_result_items(perc.result_items)

        # Ordinal 2nd -> Neural Networks From Scratch
        res_2nd = cm.resolve_references("click the second video")
        assert res_2nd["ordinal_match"] is not None
        assert res_2nd["ordinal_match"]["index"] == 2
        assert res_2nd["ordinal_match"]["ref"] == perc.result_items[1]["ref"]

        # Topic phrase ("the one about transformers") -> Transformers Deep Dive (#3)
        res_topic = cm.resolve_references("open the one about transformers")
        assert res_topic["topic_item_match"] is not None
        assert res_topic["topic_item_match"]["index"] == 3

        # Simulate navigation away then going back; last_results_list persists across empty page state
        cm.update_result_items([])
        res_back = cm.resolve_references("go back and open the 3rd")
        assert res_back["ordinal_match"] is not None
        assert res_back["ordinal_match"]["index"] == 3
        assert res_back["ordinal_match"]["ref"] == perc.result_items[2]["ref"]

        # Ambiguous topic match (two strong candidates)
        cm.update_result_items(
            [
                {"index": 1, "title": "Python ML Crash Course", "channel": "A", "ref": "e10"},
                {"index": 2, "title": "Python ML Advanced Course", "channel": "B", "ref": "e11"},
            ]
        )
        res_tie = cm.resolve_references("open the one about python ml")
        assert len(res_tie["ambiguous_item_matches"]) >= 2

        # End-to-end click second video through LLMSupervisedRunner (resolved ordinal ref -> URL #vid2)
        cm2 = ContextManager()
        provider = MockLLMProvider(
            responses=[
                json.dumps(
                    {
                        "action": "plan",
                        "workflow_spec": "Click second video",
                        "tasks": [
                            {
                                "task_id": "t1",
                                "task_name": "Click second video",
                                "description": "Click the second video",
                                "task_type": "LEAF",
                                "required_tool": "browser_automation",
                                "inputs": {"action": "click", "target": "second video"},
                            }
                        ],
                    }
                )
            ]
        )
        runner = LLMSupervisedRunner(
            planner=LLMPlanner(provider=provider),
            adapter=adapter,
            context_manager=cm2,
            visible_overlay=True,
            cursor_wait_ms=20,
        )
        out = await runner.run("click the second video", som_dir=str(tmp_path))
        assert out.ok, f"Expected click second video ok, got {out}"
        assert "#vid2" in out.url
    finally:
        await adapter.close()


@pytest.mark.asyncio
async def test_bug4_scroll_directions_inner_container_until_text_and_resnapshot(html_server: str) -> None:
    adapter = BrowserAdapter(headless=True)
    try:
        # 1. Window + "scroll a bit" + bottom/top + until_text
        await adapter.open(f"{html_server}/window_scroll.html")

        # Scroll "a bit" via wheel
        r1 = await adapter.scroll(direction="down", amount=240)
        assert r1.success
        y1 = await adapter.page.evaluate("() => window.scrollY")
        assert 150 <= y1 <= 360
        assert adapter._last_snapshot is not None

        # Scroll up back toward top
        r_top = await adapter.scroll(direction="top")
        assert r_top.success
        y_top = await adapter.page.evaluate("() => window.scrollY")
        assert y_top == 0

        # Scroll until text appears and stop cleanly
        r_until = await adapter.scroll(direction="down", amount=420, until_text="Section Target Visible")
        assert r_until.success
        vis = await adapter.page.get_by_text("Section Target Visible").first.is_visible()
        assert vis

        # Scroll to bottom
        r_bot = await adapter.scroll(direction="bottom")
        assert r_bot.success
        y_bot = await adapter.page.evaluate("() => window.scrollY")
        assert y_bot > y1

        # 2. Inner scrollable div/feed test (window itself does not overflow)
        await adapter.open(f"{html_server}/inner_feed.html")
        inner_before = await adapter.page.evaluate("() => document.getElementById('feed').scrollTop")
        assert inner_before == 0
        r_in = await adapter.scroll(direction="down", amount=260)
        assert r_in.success
        inner_after = await adapter.page.evaluate("() => document.getElementById('feed').scrollTop")
        assert inner_after > inner_before
    finally:
        await adapter.close()
