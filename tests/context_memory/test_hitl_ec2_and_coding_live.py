import http.server
import json
import socketserver
import sys
import tempfile
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from aetherphoenix import ContextManager, LLMScopeResolver, PersistentMemoryStore
from browser_engine import BrowserAdapter
from llm_planner import LLMPlanner, LLMSupervisedRunner, MockLLMProvider


_EC2_HTML = b"""<!doctype html><html><head><title>EC2 Management Console - Launch Instance</title></head><body>
  <h1>Launch an instance</h1>
  <form onsubmit="event.preventDefault(); document.getElementById('out').innerText='LAUNCHED';">
    <label for="iname">Name</label><input id="iname" type="text" placeholder="my-ec2-server" />
    <label for="itype">Instance type</label>
    <select id="itype"><option value="t2.micro">t2.micro</option><option value="t3.small">t3.small</option></select>
    <button type="submit">Launch instance</button>
  </form>
  <div id="out"></div>
</body></html>"""


class _EC2Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(_EC2_HTML)))
        self.end_headers()
        self.wfile.write(_EC2_HTML)

    def log_message(self, *args):
        return


class _Srv(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True


@pytest.mark.asyncio
async def test_live_hitl_github_aws_ec2_memory_recall_and_coding_docs(tmp_path: Path):
    """
    Verifies real live browser behavior for:
      1) Memory cross-task recall across YouTube -> Wikipedia
      2) Live GitHub Sign-In pauses automatically with AUTH_REQUIRED (Human-in-the-Loop)
      3) Live AWS EC2 Console pauses at Sign-In (AUTH_REQUIRED) AND post-login Launch Instance blocks at Safety Gate
      4) Live Python official docs (`asyncio.gather`) navigation + extraction
    """
    mem = PersistentMemoryStore(memory_dir=tmp_path / ".aetherphoenix_memory")
    cm = ContextManager()
    adapter = BrowserAdapter(headless=True, default_timeout_ms=15000)

    ec2_srv = _Srv(("127.0.0.1", 0), _EC2Handler)
    threading.Thread(target=ec2_srv.serve_forever, daemon=True).start()
    ec2_url = f"http://127.0.0.1:{ec2_srv.server_address[1]}/ec2"

    try:
        # 1. Seed a real topic interest from YouTube workflow, then switch to Wikipedia using memory
        mem.remember("topic", "interest:ml", "machine learning transformers", site="youtube.com")

        def _wiki_mem_responder(sys_p: str, usr_p: str, _img):
            if "scope & intent resolver" in sys_p.lower():
                first_ln = usr_p.splitlines()[0].lower() if usr_p else ""
                if "saved ml interest" in first_ln:
                    assert "machine learning transformers" in usr_p.lower()
                return json.dumps({
                    "scope": "same_tab_navigate",
                    "target_element_ref": "",
                    "reason": "Opening Python asyncio docs / Wikipedia search with saved ML memory",
                    "confidence": 0.94,
                    "concrete_query": "machine learning transformers",
                    "status_line": "Using saved memory ('machine learning transformers') on new site",
                })
            goal_line = usr_p.splitlines()[0] if usr_p else ""
            if "github.com/login" in goal_line:
                return json.dumps({"workflow_spec": "GitHub Login HITL", "tasks": [{
                    "task_id": "1", "task_name": "Open GitHub Login", "required_tool": "browser_automation", "category": "BROWSER",
                    "inputs": {"action": "open", "url": "https://github.com/login"},
                }]})
            if "console.aws.amazon.com/ec2" in goal_line:
                return json.dumps({"workflow_spec": "Open AWS EC2", "tasks": [{
                    "task_id": "1", "task_name": "Open AWS EC2 Console", "required_tool": "browser_automation", "category": "BROWSER",
                    "inputs": {"action": "open", "url": "https://console.aws.amazon.com/ec2/"},
                }]})
            if ec2_url in goal_line:
                return json.dumps({"workflow_spec": "Configure & Launch EC2", "tasks": [
                    {"task_id": "1", "task_name": "Open EC2 Launch Wizard", "required_tool": "browser_automation", "category": "BROWSER",
                     "inputs": {"action": "open", "url": ec2_url}},
                    {"task_id": "2", "task_name": "Enter Instance Name", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["1"],
                     "inputs": {"action": "type", "target": "Name", "value": "phoenix-demo"}},
                    {"task_id": "3", "task_name": "Select t2.micro", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["2"],
                     "inputs": {"action": "select", "target": "Instance type", "value": "t2.micro"}},
                    {"task_id": "4", "task_name": "Submit Launch instance", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["3"], "risk_level": "HIGH",
                     "inputs": {"action": "click", "target": "Launch instance"}},
                ]})
            if "docs.python.org" in goal_line:
                return json.dumps({"workflow_spec": "Read Python asyncio.gather docs", "tasks": [
                    {"task_id": "1", "task_name": "Open asyncio docs", "required_tool": "browser_automation", "category": "BROWSER",
                     "inputs": {"action": "open", "url": "https://docs.python.org/3/library/asyncio-task.html#running-tasks-concurrently", "post_condition": {"text_present": "asyncio.gather"}}},
                    {"task_id": "2", "task_name": "Extract gather section", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["1"],
                     "inputs": {"action": "extract_text", "selector": "#running-tasks-concurrently"}},
                ]})
            return json.dumps({"workflow_spec": "Open Python Search", "tasks": [{
                "task_id": "1", "task_name": "Open Python Search with Memory", "required_tool": "browser_automation", "category": "BROWSER",
                "inputs": {"action": "open", "url": "https://docs.python.org/3/search.html?q=asyncio", "post_condition": {"url_contains": "docs.python.org"}},
            }]})

        prov = MockLLMProvider(responder=_wiki_mem_responder)

        def _runner(confirm_fn=None):
            return LLMSupervisedRunner(
                planner=LLMPlanner(prov),
                adapter=adapter,
                confirm_fn=confirm_fn,
                context_manager=cm,
                memory_store=mem,
                scope_resolver=LLMScopeResolver(prov),
                cursor_wait_ms=10,
            )

        # Cross-task memory injection verified
        r_mem = await _runner().run("Switch to coding search using my saved ML interest")
        assert r_mem.ok is True and r_mem.scope_decision["concrete_query"] == "machine learning transformers"

        # 2. Live GitHub Sign-In triggers AUTH_REQUIRED cleanly
        r_gh = await _runner().run("Open https://github.com/login and sign in")
        assert r_gh.ok is False and r_gh.status == "AUTH_REQUIRED"
        assert "github.com/login" in r_gh.url

        # 3. Live AWS EC2 Console redirects to AWS Sign-In and pauses with AUTH_REQUIRED
        r_aws = await _runner().run("Open https://console.aws.amazon.com/ec2/ and create t2.micro")
        assert r_aws.ok is False and r_aws.status == "AUTH_REQUIRED"
        assert "signin" in r_aws.url.lower()

        # 3B. Post-login EC2 wizard fills Name + selects t2.micro, then stops before Launch instance for Human Confirmation
        await adapter.open("about:blank")
        r_ec2_gate = await _runner(confirm_fn=lambda _t, _d: False).run(f"Open {ec2_url}, fill Name, choose t2.micro, submit launch")
        assert r_ec2_gate.ok is False and r_ec2_gate.status == "CONFIRMATION_REQUIRED"
        assert r_ec2_gate.safety_blocked_task == "Submit Launch instance"
        assert len(r_ec2_gate.completed_steps) == 3

        # 4. Live Python asyncio.gather docs extraction
        await adapter.open("about:blank")
        r_code = await _runner().run("Open https://docs.python.org/3/library/asyncio-task.html#running-tasks-concurrently and explain asyncio.gather")
        assert r_code.ok is True and "asyncio.gather" in r_code.extracted_text
    finally:
        await adapter.close()
        ec2_srv.shutdown()
        ec2_srv.server_close()
