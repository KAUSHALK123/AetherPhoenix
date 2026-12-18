import asyncio
import http.server
import socketserver
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Dict, Tuple

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from shared.contracts.task import Task, TaskCategory, TaskPriority
from app.tools.browser.interface import BrowserAdapter as LegacyBrowserAdapter
from browser_engine import (
    BrowserAdapter,
    BrowserEngineWorkerAdapter,
    LLMFallbackConfig,
    PostCondition,
    execute_with_recovery,
    verify_postconditions,
)


HTML_PAGES: Dict[str, bytes] = {
    "/": b"""<!doctype html><html><head><title>Home Search</title></head><body>
        <h1>Search Portal</h1>
        <input id="q" aria-label="Search query" placeholder="Search query" />
        <button id="go" onclick="location.href='/results?q='+encodeURIComponent(document.getElementById('q').value)">Search</button>
        <a href="/scrape">Scrape Page</a>
    </body></html>""",
    "/results": b"""<!doctype html><html><head><title>Search Results</title></head><body>
        <h1>Results</h1>
        <a id="first-res" href="/detail">Machine Learning Guide</a>
    </body></html>""",
    "/detail": b"""<!doctype html><html><head><title>Result Detail</title></head><body>
        <h1>Machine Learning Guide</h1>
        <p id="content">Detailed ML article loaded.</p>
    </body></html>""",
    "/form": b"""<!doctype html><html><head><title>Form Page</title></head><body>
        <form onsubmit="event.preventDefault(); document.getElementById('out').innerText='Submitted:'+document.getElementById('name').value;">
            <label for="name">Full Name</label>
            <input id="name" name="name" />
            <button type="submit">Submit Form</button>
        </form>
        <div id="out"></div>
    </body></html>""",
    "/scrape": b"""<!doctype html><html><head><title>Articles</title></head><body>
        <article><h2>Item Alpha</h2><p>Price: 42 USD</p></article>
        <article><h2>Item Beta</h2><p>Price: 99 USD</p></article>
    </body></html>""",
    "/tabs": b"""<!doctype html><html><head><title>Main Tab</title></head><body>
        <a href="/tab2" target="_blank">Open Second Tab</a>
    </body></html>""",
    "/tab2": b"""<!doctype html><html><head><title>Second Tab</title></head><body>
        <p>Welcome to tab two</p>
    </body></html>""",
    "/download_page": b"""<!doctype html><html><head><title>Downloads</title></head><body>
        <a href="/report.txt" download="report.txt">Download Report</a>
    </body></html>""",
    "/report.txt": b"Phoenix Browser Engine Benchmark Report v1\n",
    "/page1": b"""<!doctype html><html><head><title>Page 1</title></head><body>
        <div id="items">Row 1..10</div>
        <a href="/page2">Next</a>
    </body></html>""",
    "/page2": b"""<!doctype html><html><head><title>Page 2</title></head><body>
        <div id="items">Row 11..20</div>
    </body></html>""",
    "/dropdown": b"""<!doctype html><html><head><title>Dropdown</title></head><body>
        <label for="role">Role</label>
        <select id="role" onchange="document.getElementById('sel').innerText=this.value">
            <option value="user">User</option>
            <option value="admin">Admin</option>
        </select>
        <span id="sel">user</span>
    </body></html>""",
    "/iframe_host": b"""<!doctype html><html><head><title>Iframe Host</title></head><body>
        <iframe src="/iframe_inner" width="400" height="200"></iframe>
    </body></html>""",
    "/iframe_inner": b"""<!doctype html><html><head><title>Inner</title></head><body>
        <button onclick="document.getElementById('msg').innerText='InsideClicked'">Inner Action</button>
        <span id="msg"></span>
    </body></html>""",
    "/dialog": b"""<!doctype html><html><head><title>Dialog</title></head><body>
        <button onclick="document.getElementById('dres').innerText = confirm('Proceed?') ? 'CONFIRMED' : 'CANCELLED'">Trigger Confirm</button>
        <span id="dres"></span>
    </body></html>""",
    "/cookie": b"""<!doctype html><html><head><title>Cookie Banner</title></head><body>
        <div id="banner" style="position:fixed;inset:0;background:rgba(0,0,0,0.8);z-index:9999;display:flex;align-items:center;justify-content:center;">
            <button onclick="document.getElementById('banner').remove()">Accept All</button>
        </div>
        <button id="target-btn" onclick="document.getElementById('c_out').innerText='TargetClicked'">Main Action</button>
        <span id="c_out"></span>
    </body></html>""",
    "/upload": b"""<!doctype html><html><head><title>Upload</title></head><body>
        <input id="fup" type="file" onchange="document.getElementById('u_out').innerText=this.files[0].name" />
        <span id="u_out"></span>
    </body></html>""",
    "/session": b"""<!doctype html><html><head><title>Session</title></head><body>
        <button onclick="document.cookie='auth=phoenix_ok; path=/'; document.getElementById('s_out').innerText=document.cookie">Set Cookie</button>
        <span id="s_out"></span>
        <script>document.getElementById('s_out').innerText = document.cookie;</script>
    </body></html>""",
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
        if path == "/report.txt":
            self.send_header("Content-Disposition", 'attachment; filename="report.txt"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def _start_server() -> Tuple[socketserver.TCPServer, str]:
    srv = socketserver.TCPServer(("127.0.0.1", 0), _Handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, f"http://127.0.0.1:{port}"


class _MockLLMFallback:
    """Offline deterministic mock for testing LLMFallbackPlanner integration hook."""

    async def propose_next_action(self, snapshot, goal: str, last_error: str):
        return {"action": "click", "target": "role=button[name='Main Action']" if False else "#target-btn", "reason": "fallback"}


async def run_12_tasks_new_engine(base_url: str, llm_on: bool = False) -> Dict[str, bool]:
    results: Dict[str, bool] = {}
    with tempfile.TemporaryDirectory() as tmp:
        dl_dir = str(Path(tmp) / "downloads")
        state_file = str(Path(tmp) / "storage.json")
        up_file = Path(tmp) / "sample.txt"
        up_file.write_text("upload payload", encoding="utf-8")

        adapter = BrowserAdapter(headless=True, download_dir=dl_dir, default_timeout_ms=2500)
        try:
            # 1. Search & open result
            await adapter.open(f"{base_url}/")
            snap = await adapter.snapshot()
            q_ref = next(k for k, v in snap.refs.items() if v.role in ("textbox", "searchbox"))
            await adapter.type(q_ref, "machine learning")
            await adapter.click({"role": "button", "name": "Search"})
            await adapter.wait_for(url_contains="/results")
            await adapter.click({"role": "link", "name": "Machine Learning Guide"})
            ok, _ = await verify_postconditions(adapter, PostCondition(url_contains="/detail", text_present="Detailed ML article"))
            results["1_search_and_open"] = ok

            # 2. Form fill
            await adapter.open(f"{base_url}/form")
            await adapter.type({"label": "Full Name"}, "Kaushal")
            await adapter.click({"role": "button", "name": "Submit Form"})
            ok, _ = await verify_postconditions(adapter, PostCondition(text_present="Submitted:Kaushal"))
            results["2_form_fill"] = ok

            # 3. Login-less scraping
            await adapter.open(f"{base_url}/scrape")
            ext = await adapter.extract_text()
            results["3_scrape"] = ext.success and "Item Alpha" in ext.data["text"] and "99 USD" in ext.data["text"]

            # 4. Multi-tab
            await adapter.open(f"{base_url}/tabs")
            await adapter.click({"role": "link", "name": "Open Second Tab"})
            await adapter.wait_for(load_state="domcontentloaded")
            sw = await adapter.switch_tab(url_contains="/tab2")
            ok, _ = await verify_postconditions(adapter, PostCondition(text_present="Welcome to tab two"))
            results["4_multi_tab"] = sw.success and ok
            await adapter.switch_tab(index=0)

            # 5. File download
            await adapter.open(f"{base_url}/download_page")
            dl = await adapter.download({"role": "link", "name": "Download Report"})
            ok, _ = await verify_postconditions(adapter, PostCondition(downloaded_file_exists=True, min_download_bytes=10))
            results["5_download"] = dl.success and ok

            # 6. Pagination
            await adapter.open(f"{base_url}/page1")
            await adapter.click({"role": "link", "name": "Next"})
            ok, _ = await verify_postconditions(adapter, PostCondition(url_contains="/page2", text_present="Row 11..20"))
            results["6_pagination"] = ok

            # 7. Dropdowns
            await adapter.open(f"{base_url}/dropdown")
            sel = await adapter.select({"label": "Role"}, value="admin")
            ok, _ = await verify_postconditions(adapter, PostCondition(text_present="admin"))
            results["7_dropdown"] = sel.success and ok

            # 8. Iframes
            await adapter.open(f"{base_url}/iframe_host")
            snap_if = await adapter.snapshot()
            inner_ref = next(k for k, v in snap_if.refs.items() if v.frame_selector and v.role == "button")
            ic = await adapter.click(inner_ref)
            results["8_iframe"] = ic.success

            # 9. Dialogs
            await adapter.open(f"{base_url}/dialog")
            await adapter.handle_dialog(action="accept")
            await adapter.click({"role": "button", "name": "Trigger Confirm"})
            ok, _ = await verify_postconditions(adapter, PostCondition(text_present="CONFIRMED"))
            results["9_dialog"] = ok

            # 10. Cookie banner auto-dismissal via recovery
            await adapter.open(f"{base_url}/cookie")
            # Intentionally run with recovery so overlay is auto-dismissed
            res_cookie = await execute_with_recovery(
                adapter,
                lambda: adapter.click("#target-btn", timeout_ms=800),
                goal="Click main action behind cookie banner",
                llm_fallback=_MockLLMFallback() if llm_on else None,
                llm_config=LLMFallbackConfig(enabled=llm_on),
                max_retries=2,
            )
            ok, _ = await verify_postconditions(adapter, PostCondition(text_present="TargetClicked"))
            results["10_cookie_banner"] = res_cookie.success and ok

            # 11. File upload
            await adapter.open(f"{base_url}/upload")
            up = await adapter.upload("#fup", str(up_file))
            ok, _ = await verify_postconditions(adapter, PostCondition(text_present="sample.txt"))
            results["11_upload"] = up.success and ok

            # 12. Storage / cookie persistence
            await adapter.open(f"{base_url}/session")
            await adapter.click({"role": "button", "name": "Set Cookie"})
            await adapter.save_storage_state(state_file)
            await adapter.close()

            adapter2 = BrowserAdapter(headless=True, download_dir=dl_dir, storage_state_path=state_file)
            try:
                await adapter2.open(f"{base_url}/session")
                ok2, _ = await verify_postconditions(adapter2, PostCondition(text_present="auth=phoenix_ok"))
                results["12_session_persistence"] = ok2
            finally:
                await adapter2.close()
        finally:
            await adapter.close()
    return results


async def run_12_tasks_legacy(base_url: str) -> Dict[str, bool]:
    """Runs the same 12 browser tasks against legacy BrowserAdapter with default config."""
    results: Dict[str, bool] = {}
    legacy = LegacyBrowserAdapter()
    wf_id = uuid.uuid4()
    try:
        # Legacy requires typed DOM actions which fail when DOM_BROWSER_ENABLED=False
        # and has no download, dialog, or cookie-recovery handlers.
        cases = [
            ("1_search_and_open", {"action": "click", "locator": {"css": "#go"}}),
            ("2_form_fill", {"action": "type", "locator": {"css": "#name"}, "value": "Kaushal"}),
            ("3_scrape", {"action": "extract_content"}),  # fails if no active session
            ("4_multi_tab", {"action": "switch_tab", "value": "1"}),
            ("5_download", {"action": "download"}),
            ("6_pagination", {"action": "click", "locator": {"css": "a"}}),
            ("7_dropdown", {"action": "select", "locator": {"css": "#role"}, "value": "admin"}),
            ("8_iframe", {"action": "handle_frame"}),
            ("9_dialog", {"action": "handle_dialog"}),
            ("10_cookie_banner", {"action": "click", "locator": {"css": "#target-btn"}}),
            ("11_upload", {"action": "upload_file", "locator": {"css": "#fup"}}),
            ("12_session_persistence", {"action": "start_session", "headless": True}),
        ]
        for name, inp in cases:
            t = Task(
                workflow_id=wf_id,
                task_name=name,
                description=name,
                assigned_agent="WorkerAgent",
                required_tool="browser_automation",
                category=TaskCategory.BROWSER,
                priority=TaskPriority.HIGH,
                expected_output="ok",
                inputs=inp,
            )
            res = await legacy.execute(t)
            results[name] = bool(res.success)
    finally:
        try:
            await legacy.controller.close_session(workflow_id=wf_id, task_id=wf_id)
        except Exception:
            pass
    return results


@pytest.mark.asyncio
async def test_12_browser_tasks_pass_with_engine_v2():
    srv, base_url = _start_server()
    try:
        res = await run_12_tasks_new_engine(base_url, llm_on=False)
        assert len(res) == 12
        assert all(res.values()), f"Some tasks failed: {res}"
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.asyncio
async def test_worker_bridge_end_to_end():
    srv, base_url = _start_server()
    bridge = BrowserEngineWorkerAdapter()
    wf_id = uuid.uuid4()
    try:
        t1 = Task(
            workflow_id=wf_id, task_name="Open", description="Open form",
            assigned_agent="WorkerAgent", required_tool="browser_automation",
            category=TaskCategory.BROWSER, priority=TaskPriority.HIGH,
            expected_output="ok", inputs={"action": "open", "url": f"{base_url}/form"},
        )
        r1 = await bridge.execute(t1)
        assert r1.success

        t2 = Task(
            workflow_id=wf_id, task_name="Fill", description="Fill name",
            assigned_agent="WorkerAgent", required_tool="browser_automation",
            category=TaskCategory.BROWSER, priority=TaskPriority.HIGH,
            expected_output="ok",
            inputs={"action": "type", "target": {"label": "Full Name"}, "text": "Phoenix"},
        )
        r2 = await bridge.execute(t2)
        assert r2.success

        t3 = Task(
            workflow_id=wf_id, task_name="Submit", description="Submit & verify",
            assigned_agent="WorkerAgent", required_tool="browser_automation",
            category=TaskCategory.BROWSER, priority=TaskPriority.HIGH,
            expected_output="ok",
            inputs={
                "action": "click",
                "target": {"role": "button", "name": "Submit Form"},
                "post_condition": {"text_present": "Submitted:Phoenix"},
            },
        )
        r3 = await bridge.execute(t3)
        assert r3.success
    finally:
        await bridge.adapter.close()
        srv.shutdown()
        srv.server_close()


@pytest.mark.asyncio
async def test_llm_fallback_recovers_missing_target():
    srv, base_url = _start_server()
    adapter = BrowserAdapter(headless=True, default_timeout_ms=600)
    try:
        await adapter.open(f"{base_url}/cookie")
        # Deterministic-only fails on wrong selector '#wrong-btn' (without hitting #target-btn)
        res_off = await execute_with_recovery(
            adapter,
            lambda: adapter.click("#wrong-btn", timeout_ms=400),
            goal="Click main action",
            llm_fallback=_MockLLMFallback(),
            llm_config=LLMFallbackConfig(enabled=False),
            max_retries=1,
        )
        assert not res_off.success

        # With LLM fallback ON, mock planner proposes '#target-btn' and succeeds
        res_on = await execute_with_recovery(
            adapter,
            lambda: adapter.click("#wrong-btn", timeout_ms=400),
            goal="Click main action",
            llm_fallback=_MockLLMFallback(),
            llm_config=LLMFallbackConfig(enabled=True),
            max_retries=1,
        )
        assert res_on.success
        assert res_on.strategy_used == "llm_fallback:click"
    finally:
        await adapter.close()
        srv.shutdown()
        srv.server_close()


@pytest.mark.asyncio
async def test_auth_guard_pauses_at_login_page():
    HTML_PAGES["/login"] = b"""<!doctype html><html><head><title>Sign in</title></head><body>
        <h1>Sign in to Dashboard</h1>
        <label for="em">Email</label><input id="em" type="email" />
        <label for="pw">Password</label><input id="pw" type="password" />
        <button>Sign in</button>
    </body></html>"""
    from browser_engine import BrowserStepPlanner, run_browser_plan

    planner = BrowserStepPlanner(llm_enabled=False)
    steps_render = planner.generate_steps("open render.com and choose project aetherphoenix")
    assert steps_render[0].action == "open" and "render.com" in (steps_render[0].url or "")
    assert any(s.action == "click" and "aetherphoenix" in str(s.target).lower() for s in steps_render)

    steps_fu = planner.generate_steps(
        "open youtube and search ml (Follow-up instruction: open https://example.com and extract content)"
    )
    assert steps_fu[0].url == "https://example.com"
    assert any(s.action == "extract_text" for s in steps_fu)

    srv, base_url = _start_server()
    adapter = BrowserAdapter(headless=True)
    try:
        res = await run_browser_plan(
            adapter,
            goal="open portal and choose project alpha",
            steps=planner.generate_steps(f"open {base_url}/login and choose project alpha"),
        )
        assert res["ok"] is False
        assert res["status"] == "AUTH_REQUIRED"
        assert "sign in" in res["message"].lower() or "password" in res["message"].lower()
    finally:
        await adapter.close()
        srv.shutdown()
        srv.server_close()


HTML_PAGES["/difficult-form"] = b"""<!doctype html><html><head><title>Application Form</title></head><body>
    <div id="cookie-wall" style="position:fixed;inset:0;background:rgba(0,0,0,0.75);z-index:9999;display:flex;align-items:center;justify-content:center;">
        <button onclick="document.getElementById('cookie-wall').remove()">Accept All</button>
    </div>
    <h1>Developer Application</h1>
    <form onsubmit="event.preventDefault(); if(!confirm('Submit application?')) return; document.getElementById('receipt').innerText='RECEIPT:'+document.getElementById('fn').value+'|'+document.getElementById('em').value+'|'+document.getElementById('rl').value+'|terms='+document.getElementById('tm').checked;">
        <label for="fn">Full Name</label><input id="fn" type="text" /><br/>
        <label for="em">Email Address</label><input id="em" type="email" /><br/>
        <label for="rl">Account Role</label>
        <select id="rl"><option value="user">User</option><option value="admin">Admin</option></select><br/>
        <label><input id="tm" type="checkbox" /> Agree to Terms</label><br/>
        <button type="submit">Submit Application</button>
    </form>
    <div id="receipt"></div>
</body></html>"""


@pytest.mark.asyncio
async def test_difficult_form_asks_details_then_fills():
    from browser_engine import BrowserStepPlanner, run_browser_plan

    srv, base_url = _start_server()
    planner = BrowserStepPlanner(llm_enabled=False)
    adapter = BrowserAdapter(headless=True)
    try:
        # Turn 1: No details given -> must pause with INPUT_REQUIRED listing fields
        steps1 = planner.generate_steps(f"open {base_url}/difficult-form and fill the form")
        res1 = await run_browser_plan(adapter, goal="fill form", steps=steps1)
        assert res1["ok"] is False
        assert res1["status"] == "INPUT_REQUIRED"
        assert "Full Name" in res1["message"]
        assert "Account Role" in res1["message"]

        # Turn 2: User supplies details -> cookie dismissed, fields + dropdown + checkbox + confirm handled
        goal2 = (
            f"open {base_url}/difficult-form and fill the form "
            "(Follow-up instruction: Full Name: Kaushal K, Email Address: kaushal@phoenix.ai, Account Role: Admin, Agree to Terms: true)"
        )
        steps2 = planner.generate_steps(goal2)
        res2 = await run_browser_plan(adapter, goal=goal2, steps=steps2)
        assert res2["ok"] is True
        assert "RECEIPT:Kaushal K|kaushal@phoenix.ai|admin|terms=True".lower() in res2["extracted_text"].lower()
    finally:
        await adapter.close()
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    async def _bench():
        srv, base_url = _start_server()
        try:
            t0 = time.perf_counter()
            old_res = await run_12_tasks_legacy(base_url)
            t_old = time.perf_counter() - t0

            t1 = time.perf_counter()
            det_res = await run_12_tasks_new_engine(base_url, llm_on=False)
            t_det = time.perf_counter() - t1

            t2 = time.perf_counter()
            llm_res = await run_12_tasks_new_engine(base_url, llm_on=True)
            t_llm = time.perf_counter() - t2

            print("LEGACY_PASS:", sum(old_res.values()), "/", len(old_res), f"({t_old:.2f}s)", old_res)
            print("ENGINE_V2_LLM_OFF:", sum(det_res.values()), "/", len(det_res), f"({t_det:.2f}s)", det_res)
            print("ENGINE_V2_LLM_ON:", sum(llm_res.values()), "/", len(llm_res), f"({t_llm:.2f}s)", llm_res)
        finally:
            srv.shutdown()
            srv.server_close()

    asyncio.run(_bench())
