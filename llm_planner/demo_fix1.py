import asyncio
import http.server
import json
import socketserver
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.planner.decomposer import TaskDecompositionEngine
from app.tools.browser.interface import BrowserAdapter as LegacyBrowserAdapter
from browser_engine import BrowserAdapter
from llm_planner import GoalInputLayer, LLMPlanner, LLMSupervisedRunner, MockLLMProvider, build_llm_provider


HTML_PAGES: dict[str, bytes] = {
    "/": b"""<!doctype html><html><head><title>Fix1 Portal</title></head><body>
        <h1>Search Portal</h1>
        <input id="q" aria-label="Search query" placeholder="Search query" />
        <button id="go" onclick="location.href='/results?q='+encodeURIComponent(document.getElementById('q').value)">Search</button>
    </body></html>""",
    "/results": b"""<!doctype html><html><head><title>Results</title></head><body>
        <a href="/detail">AetherPhoenix Spec</a>
    </body></html>""",
    "/detail": b"""<!doctype html><html><head><title>Spec Detail</title></head><body>
        <p id="out">Deterministic verification confirmed</p>
    </body></html>""",
    "/form": b"""<!doctype html><html><head><title>Order Form</title></head><body>
        <form onsubmit="event.preventDefault(); document.getElementById('f_out').innerText='SUBMITTED:'+document.getElementById('user').value+'|'+document.getElementById('role').value;">
            <label for="user">Applicant Name</label><input id="user" type="text" />
            <label for="role">Plan Tier</label>
            <select id="role"><option value="starter">Starter</option><option value="pro">Pro</option></select>
            <button type="submit">Submit Order</button>
        </form>
        <div id="f_out"></div>
    </body></html>""",
    "/canvas_widget": b"""<!doctype html><html><head><title>Canvas Control</title></head><body>
        <canvas id="c" width="220" height="80" style="border:1px solid #333"></canvas>
        <button id="icon-btn" style="width:40px;height:36px" onclick="document.getElementById('w_out').innerText='WIDGET_ACTIVATED'"></button>
        <div id="w_out"></div>
    </body></html>""",
    "/overlay": b"""<!doctype html><html><head><title>Consent Overlay</title></head><body>
        <div id="cookie" style="position:fixed;inset:0;background:rgba(0,0,0,0.8);z-index:9999;display:flex;align-items:center;justify-content:center;">
            <button onclick="document.getElementById('cookie').remove()">Accept All</button>
        </div>
        <button id="reveal" onclick="document.getElementById('sec').innerText='OVERLAY_PASSED'">Reveal Content</button>
        <div id="sec"></div>
    </body></html>""",
    "/tabs": b"""<!doctype html><html><head><title>Main Docs</title></head><body>
        <a href="/download" target="_blank">Open Download Tab</a>
    </body></html>""",
    "/download": b"""<!doctype html><html><head><title>Release Tab</title></head><body>
        <a href="/bundle.txt" download="bundle.txt">Download Release</a>
    </body></html>""",
    "/bundle.txt": b"AetherPhoenix Fix 1 Release Bundle v1\n",
}


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        body = HTML_PAGES.get(path)
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        ctype = "text/plain" if path.endswith(".txt") else "text/html; charset=utf-8"
        self.send_header("Content-Type", ctype)
        if path == "/bundle.txt":
            self.send_header("Content-Disposition", 'attachment; filename="bundle.txt"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


class _ThreadingHTTPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_demo_server() -> tuple[socketserver.TCPServer, str]:
    srv = _ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def _scripted_task_plan(base_url: str, key: str) -> str:
    plans = {
        "1_search_and_open": {
            "workflow_spec": "Search portal and open AetherPhoenix Spec",
            "tasks": [
                {"task_id": "s1", "task_name": "Open portal", "required_tool": "browser_automation", "category": "BROWSER",
                 "inputs": {"action": "open", "url": f"{base_url}/", "post_condition": {"url_contains": base_url}}},
                {"task_id": "s2", "task_name": "Type search query", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["s1"],
                 "inputs": {"action": "type", "target": "Search query", "value": "phoenix"}},
                {"task_id": "s3", "task_name": "Click Search", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["s2"],
                 "inputs": {"action": "click", "target": "Search", "post_condition": {"url_contains": "/results"}}},
                {"task_id": "s4", "task_name": "Open AetherPhoenix Spec", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["s3"],
                 "inputs": {"action": "click", "target": "AetherPhoenix Spec", "post_condition": {"url_contains": "/detail", "text_present": "Deterministic verification confirmed"}}},
            ],
        },
        "2_form_fill_and_confirm": {
            "workflow_spec": "Fill form and submit with confirmation",
            "tasks": [
                {"task_id": "f1", "task_name": "Open form", "required_tool": "browser_automation", "category": "BROWSER",
                 "inputs": {"action": "open", "url": f"{base_url}/form"}},
                {"task_id": "f2", "task_name": "Fill Applicant Name", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["f1"],
                 "inputs": {"action": "type", "target": "Applicant Name", "value": "Kaushal"}},
                {"task_id": "f3", "task_name": "Select Plan Tier", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["f2"],
                 "inputs": {"action": "select", "target": "Plan Tier", "value": "pro"}},
                {"task_id": "f4", "task_name": "Submit Order", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["f3"], "risk_level": "HIGH",
                 "inputs": {"action": "click", "target": "Submit Order", "post_condition": {"text_present": "SUBMITTED:Kaushal|pro"}}},
            ],
        },
        "3_canvas_unlabeled_widget": {
            "workflow_spec": "Perceive canvas + click unlabeled icon button via SoM",
            "tasks": [
                {"task_id": "c1", "task_name": "Open canvas widget", "required_tool": "browser_automation", "category": "BROWSER",
                 "inputs": {"action": "open", "url": f"{base_url}/canvas_widget"}},
                {"task_id": "c2", "task_name": "Click unlabeled button #icon-btn", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["c1"],
                 "inputs": {"action": "click", "target": "#icon-btn", "post_condition": {"text_present": "WIDGET_ACTIVATED"}}},
            ],
        },
        "4_cookie_overlay_and_extract": {
            "workflow_spec": "Dismiss cookie overlay and reveal content",
            "tasks": [
                {"task_id": "o1", "task_name": "Open overlay page", "required_tool": "browser_automation", "category": "BROWSER",
                 "inputs": {"action": "open", "url": f"{base_url}/overlay"}},
                {"task_id": "o2", "task_name": "Click Reveal Content", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["o1"],
                 "inputs": {"action": "click", "target": "Reveal Content", "post_condition": {"text_present": "OVERLAY_PASSED"}}},
            ],
        },
        "5_multi_tab_and_download": {
            "workflow_spec": "Open second tab, switch tab, download bundle",
            "tasks": [
                {"task_id": "d1", "task_name": "Open tabs page", "required_tool": "browser_automation", "category": "BROWSER",
                 "inputs": {"action": "open", "url": f"{base_url}/tabs"}},
                {"task_id": "d2", "task_name": "Click Open Download Tab", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["d1"],
                 "inputs": {"action": "click", "target": "Open Download Tab"}},
                {"task_id": "d3", "task_name": "Switch to download tab", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["d2"],
                 "inputs": {"action": "switch_tab", "url_contains": "/download"}},
                {"task_id": "d4", "task_name": "Download Release", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["d3"],
                 "inputs": {"action": "download", "target": "Download Release", "post_condition": {"downloaded_file_exists": True, "min_download_bytes": 10}}},
            ],
        },
    }
    return json.dumps(plans[key])


async def run_5_task_comparison(live_llm: bool = False) -> dict[str, dict[str, bool]]:
    srv, base_url = start_demo_server()
    task_goals = {
        "1_search_and_open": f"Open {base_url}/, search for 'phoenix', click 'AetherPhoenix Spec', verify article.",
        "2_form_fill_and_confirm": f"Open {base_url}/form, fill Applicant Name 'Kaushal', choose Plan Tier 'pro', and submit order.",
        "3_canvas_unlabeled_widget": f"Open {base_url}/canvas_widget and click the unlabeled widget button.",
        "4_cookie_overlay_and_extract": f"Open {base_url}/overlay, clear any blocking overlay, click Reveal Content.",
        "5_multi_tab_and_download": f"Open {base_url}/tabs, open download tab, switch to it, and download bundle.",
    }
    legacy_res: dict[str, bool] = {}
    llm_res: dict[str, bool] = {}

    try:
        # Legacy path: LegacyBrowserAdapter handles only simple navigate+extract, lacks DOM refs/form/SoM/tab/download
        from uuid import uuid4
        from shared.contracts.task import Task, TaskCategory

        legacy = LegacyBrowserAdapter(permission_manager=False)
        decomp = TaskDecompositionEngine()
        for key, goal in task_goals.items():
            ok = False
            try:
                wf = uuid4()
                dplan = decomp.decompose_goal(goal, wf)
                leaf = next((t for t in dplan.tasks if t.required_tool), None)
                if leaf:
                    res = await legacy.execute(
                        Task(
                            workflow_id=wf,
                            task_name=leaf.task_name,
                            description=leaf.description,
                            required_tool="browser_adapter",
                            category=TaskCategory.BROWSER,
                            expected_output="done",
                            inputs=leaf.inputs,
                        )
                    )
                    # Verify whether concrete end-goal text/download was actually reached
                    out_txt = json.dumps(res.output or {})
                    ok = res.success and (
                        ("Deterministic verification" in out_txt)
                        or ("SUBMITTED:" in out_txt)
                        or ("WIDGET_ACTIVATED" in out_txt)
                        or ("OVERLAY_PASSED" in out_txt)
                    )
            except Exception:
                ok = False
            legacy_res[key] = ok
        try:
            await legacy.controller.close_session(workflow_id=uuid4(), task_id=uuid4())
        except Exception:
            pass

        # Fix 1 LLM path
        with tempfile.TemporaryDirectory() as tmp:
            dl_dir = str(Path(tmp) / "downloads")
            som_dir = str(Path(tmp) / "som")
            adapter = BrowserAdapter(headless=True, download_dir=dl_dir, default_timeout_ms=3000)
            try:
                for key, goal in task_goals.items():
                    if live_llm:
                        provider = build_llm_provider()
                    else:
                        def _resp(_sys, usr, _img, k=key):
                            if "Examine the Set-of-Marks" in _sys:
                                return "Detected unlabeled button #icon-btn at mark [2] next to canvas."
                            return _scripted_task_plan(base_url, k)
                        provider = MockLLMProvider(responder=_resp)

                    planner = LLMPlanner(provider=provider)
                    runner = LLMSupervisedRunner(
                        planner=planner,
                        adapter=adapter,
                        confirm_fn=lambda _task, _dec: True,
                    )
                    out = await runner.run(goal=goal, som_dir=som_dir)
                    llm_res[key] = out.ok
            finally:
                await adapter.close()
    finally:
        srv.shutdown()
        srv.server_close()

    return {"legacy": legacy_res, "llm_planner": llm_res}


if __name__ == "__main__":
    live = "--live" in sys.argv
    gil = GoalInputLayer()
    confirmed = gil.from_text("Run Fix 1 5-task comparison benchmark")
    print(f"Input Confirmed: {confirmed.confirmed_goal}")
    t0 = time.perf_counter()
    report = asyncio.run(run_5_task_comparison(live_llm=live))
    dt = time.perf_counter() - t0
    print("\n=== Fix 1 Benchmark: Legacy vs LLM Planner ===")
    for k in report["llm_planner"]:
        print(f"  {k:32s}  Legacy={report['legacy'][k]}  LLM_Fix1={report['llm_planner'][k]}")
    l_pass = sum(report["legacy"].values())
    m_pass = sum(report["llm_planner"].values())
    print(f"\nLegacy Pass Rate:      {l_pass}/5")
    print(f"LLM Planner Pass Rate: {m_pass}/5  (elapsed: {dt:.2f}s)")
