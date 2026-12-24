import asyncio
import http.server
import json
import socketserver
import threading
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from api.server import OverlayAPIService
from browser_engine import BrowserAdapter
from llm_planner import LLMPlanner, LLMSupervisedRunner, MockLLMProvider


HTML = {
    "/youtube": b"""<!doctype html><html><head><title>YouTube Mock</title></head><body>
      <header>YouTube</header>
      <input id="search" aria-label="Search" placeholder="Search YouTube" />
      <button id="search-btn" onclick="location.href='/results?search_query='+encodeURIComponent(document.getElementById('search').value)">Search</button>
    </body></html>""",
    "/results": b"""<!doctype html><html><head><title>ML Results - YouTube</title></head><body>
      <a href="/watch?v=1">Machine Learning Explained for Beginners</a>
    </body></html>""",
}


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        p = self.path.split("?", 1)[0]
        body = HTML.get(p)
        if not body:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        return


class _Srv(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True


async def reproduce():
    srv = _Srv(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base_url = f"http://127.0.0.1:{srv.server_address[1]}"

    turn1_plan = json.dumps({
        "workflow_spec": "Open YouTube",
        "tasks": [{
            "task_id": "t1",
            "task_name": "Open YouTube",
            "description": "Navigate to YouTube mock page",
            "task_type": "LEAF",
            "required_tool": "browser_automation",
            "category": "BROWSER",
            "inputs": {"action": "open", "url": f"{base_url}/youtube"},
        }],
    })

    # Simulate an LLM receiving Step 2 prompt WITHOUT session context or page perception:
    # Because user_prompt has ONLY "User Goal: type something related to ML" and zero URL/tabs/history,
    # an honest stateless LLM either has to clarify (asking where/which site) or emit a generic guess failing in-page search.
    def _stateless_responder(sys_prompt: str, usr_prompt: str, img_path: str | None) -> str:
        if "open YouTube" in usr_prompt:
            return turn1_plan
        # Check if prior turn or active URL was provided to the planner
        if "/youtube" not in usr_prompt and "Search" not in usr_prompt:
            return json.dumps({
                "status": "clarifying",
                "question": "Which website or search box should I type into? I have no active tab or conversation history.",
                "options": ["Current page", "Google search"],
            })
        return turn1_plan

    svc = OverlayAPIService(token="repro-tok")
    adapter = BrowserAdapter(headless=True)
    svc.adapter = adapter
    provider = MockLLMProvider(responder=_stateless_responder)

    try:
        # Turn 1: "open YouTube"
        r1 = await LLMSupervisedRunner(LLMPlanner(provider), adapter=adapter, visible_overlay=False).run("open YouTube")
        # Turn 2: "type something related to ML" through exact current OverlayAPIService / LLMSupervisedRunner flow
        r2 = await LLMSupervisedRunner(LLMPlanner(provider), adapter=adapter, visible_overlay=False).run("type something related to ML")

        report = {
            "turn1": {"ok": r1.ok, "status": r1.status, "url": r1.url},
            "turn2": {
                "ok": r2.ok,
                "status": r2.status,
                "url": r2.url,
                "clarification": r2.clarification.model_dump() if r2.clarification else None,
                "page_url_still_open": adapter.page.url if adapter.page else None,
            },
            "captured_planner_call_turn2": {
                "user_prompt": provider.calls[1]["user_prompt"],
                "image_path": provider.calls[1]["image_path"],
                "system_prompt_has_scope_resolver": "scope" in provider.calls[1]["system_prompt"].lower() and "in_page" in provider.calls[1]["system_prompt"],
                "active_tab_url_passed_to_planner": "/youtube" in provider.calls[1]["user_prompt"],
                "prior_turns_passed_to_planner": "open YouTube" in provider.calls[1]["user_prompt"],
                "interactive_elements_passed_to_planner": "Search" in provider.calls[1]["user_prompt"],
            },
        }
        print(json.dumps(report, indent=2))
    finally:
        await adapter.close()
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    asyncio.run(reproduce())
