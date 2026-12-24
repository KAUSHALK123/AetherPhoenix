import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from browser_engine import BrowserAdapter
from llm_planner import (
    ActionAuditLogger,
    LLMPlanner,
    LLMSupervisedRunner,
    MockLLMProvider,
    is_url_in_allowlist,
)


def _start_server(tmp_path: Path) -> tuple[ThreadingHTTPServer, int]:
    (tmp_path / "safe.html").write_text(
        "<!doctype html><html><head><title>Safe Page</title></head>"
        "<body><button id='goBtn' onclick=\"this.textContent='Clicked'\">Click Me</button></body></html>",
        encoding="utf-8",
    )
    handler = partial(SimpleHTTPRequestHandler, directory=str(tmp_path))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, int(srv.server_address[1])


@pytest.mark.asyncio
async def test_g2_domain_allowlist_blocks_off_domain_and_logs_append_only_audit(tmp_path: Path):
    """Verifies G-2: off-allowlist URLs are blocked pre-execution and audit logs remain append-only."""
    srv, port = _start_server(tmp_path)
    audit_file = tmp_path / "audit.jsonl"
    logger = ActionAuditLogger(audit_file)

    ok_host, _ = is_url_in_allowlist("https://sub.example.com/a", ["example.com"])
    bad_host, reason = is_url_in_allowlist("https://evil.org/phish", ["example.com"])
    assert ok_host is True
    assert bad_host is False and "evil.org" in reason

    adapter = BrowserAdapter(headless=True)
    try:
        # 1. Blocked domain BEFORE dispatch
        blocked_plan = json.dumps({
            "workflow_spec": "Open blocked external URL",
            "tasks": [{
                "task_id": "step_1",
                "task_name": "Open disallowed domain",
                "description": "Navigate to disallowed.invalid",
                "task_type": "LEAF",
                "required_tool": "browser_automation",
                "category": "BROWSER",
                "risk_level": "LOW",
                "expected_output": "blocked",
                "inputs": {"action": "open", "url": "https://disallowed.invalid/login"},
            }],
        })
        planner_block = LLMPlanner(provider=MockLLMProvider(responses=[blocked_plan]))
        runner_block = LLMSupervisedRunner(
            planner=planner_block,
            adapter=adapter,
            allowed_domains=["127.0.0.1"],
            audit_logger=logger,
            visible_overlay=False,
        )
        res_block = await runner_block.run("Open disallowed.invalid")
        assert res_block.ok is False
        assert res_block.status == "BLOCKED_DOMAIN"
        assert "disallowed.invalid" in res_block.error

        # 2. Allowed domain runs & appends without overwriting prior block entry
        ok_plan = json.dumps({
            "workflow_spec": "Open safe local page and click",
            "tasks": [
                {
                    "task_id": "step_1",
                    "task_name": "Open Safe Page",
                    "description": "Open safe localhost page",
                    "task_type": "LEAF",
                    "required_tool": "browser_automation",
                    "category": "BROWSER",
                    "risk_level": "LOW",
                    "expected_output": "page loaded",
                    "inputs": {"action": "open", "url": f"http://127.0.0.1:{port}/safe.html"},
                },
                {
                    "task_id": "step_2",
                    "task_name": "Click Button",
                    "description": "Click button on safe page",
                    "task_type": "LEAF",
                    "required_tool": "browser_automation",
                    "category": "BROWSER",
                    "risk_level": "LOW",
                    "expected_output": "clicked",
                    "inputs": {"action": "click", "target": "#goBtn"},
                },
            ],
        })
        planner_ok = LLMPlanner(provider=MockLLMProvider(responses=[ok_plan]))
        runner_ok = LLMSupervisedRunner(
            planner=planner_ok,
            adapter=adapter,
            allowed_domains=["127.0.0.1"],
            audit_logger=logger,
            visible_overlay=False,
        )
        res_ok = await runner_ok.run("Click safe button")
        assert res_ok.ok is True

        entries = logger.read_entries()
        assert len(entries) == 3
        assert entries[0]["event"] == "pre_action_blocked"
        assert entries[1]["event"] == "action_executed" and entries[1]["result"] == "ok"
        assert entries[2]["event"] == "action_executed" and entries[2]["result"] == "ok"
    finally:
        await adapter.close()
        srv.shutdown()
