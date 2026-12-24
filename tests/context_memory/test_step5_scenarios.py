import asyncio
import http.server
import json
import os
import shutil
import socket
import socketserver
import sys
import tempfile
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
import uvicorn

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from aetherphoenix import ContextManager, LLMScopeResolver, PersistentMemoryStore
from api.server import OverlayAPIService, create_app
from browser_engine import BrowserAdapter
from llm_planner import LLMPlanner, LLMSupervisedRunner, MockLLMProvider


class _MockSitesHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        q = (qs.get("search_query") or qs.get("k") or qs.get("q") or [""])[0]

        if path == "/youtube":
            body = """<!doctype html><html><head><title>YouTube Mock</title></head><body>
              <h1>YouTube</h1>
              <input id="yt-search" aria-label="Search YouTube" placeholder="Search" />
              <button id="yt-go" onclick="location.href='/yt_results?search_query='+encodeURIComponent(document.getElementById('yt-search').value)">Search</button>
            </body></html>"""
        elif path == "/yt_results":
            body = f"""<!doctype html><html><head><title>{q} - YouTube Results</title></head><body>
              <h1>Results for {q}</h1>
              <input id="yt-search" aria-label="Search YouTube" value="{q}" />
              <button id="yt-go" onclick="location.href='/yt_results?search_query='+encodeURIComponent(document.getElementById('yt-search').value)">Search</button>
              <a href="/watch?v=1">1. Intro Video on {q}</a>
              <a href="/watch?v=2">2. Deep Dive Second Video on {q}</a>
            </body></html>"""
        elif path == "/watch":
            vid = (qs.get("v") or ["1"])[0]
            body = f"""<!doctype html><html><head><title>Playing Video {vid}</title></head><body>
              <h1 id="vid">Playing Video {vid}</h1>
            </body></html>"""
        elif path == "/google":
            body = """<!doctype html><html><head><title>Google Mock</title></head><body>
              <input id="g-q" aria-label="Search Google" placeholder="Search Google" />
              <button id="g-go" onclick="location.href='/google_results?q='+encodeURIComponent(document.getElementById('g-q').value)">Google Search</button>
            </body></html>"""
        elif path == "/google_results":
            body = f"""<!doctype html><html><head><title>{q} - Google Search</title></head><body>
              <h1>Google Results: {q}</h1>
            </body></html>"""
        elif path == "/amazon":
            body = """<!doctype html><html><head><title>Amazon Mock</title></head><body>
              <input id="amz-q" aria-label="Search Amazon" placeholder="Search Amazon" />
              <button id="amz-go" onclick="location.href='/amz_results?k='+encodeURIComponent(document.getElementById('amz-q').value)">Go</button>
            </body></html>"""
        elif path == "/amz_results":
            body = f"""<!doctype html><html><head><title>Amazon: {q}</title></head><body>
              <h1>Amazon results for {q}</h1>
            </body></html>"""
        elif path == "/dual_targets":
            body = """<!doctype html><html><head><title>Portal Dual Inputs</title></head><body>
              <label for="p1">Product Search</label><input id="p1" type="text" />
              <label for="p2">Order Tracking ID</label><input id="p2" type="text" />
            </body></html>"""
        elif path == "/login":
            body = """<!doctype html><html><head><title>Account Sign In</title></head><body>
              <p>Secret Private Balance $99999</p>
              <label for="pw">Password</label><input id="pw" type="password" value="UltraSecretPw99" />
            </body></html>"""
        else:
            self.send_response(404)
            self.end_headers()
            return

        raw = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        return


class _Srv(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True


def _make_context_aware_provider(base_url: str) -> MockLLMProvider:
    """
    Faithful mock LLM verifying that the ACTUAL ContextManager prompt block & PersistentMemory
    drives every ScopeResolver + Planner decision (never ignores missing context).
    """

    def _respond(sys_prompt: str, usr_prompt: str, _img: str | None) -> str:
        low_u = usr_prompt.lower()
        is_scope = "scope & intent resolver" in sys_prompt.lower()

        if is_scope:
            lines_u = low_u.splitlines()
            user_instr = lines_u[0] if lines_u else low_u
            # Obey stored user override preference from Relevant Long-Term Memories (Scenario 5)
            has_new_tab_pref = "prefer 'new_tab'" in low_u
            # Check Active Tab line specifically (not older tabs/history!) so multi-tab context routes accurately
            active_line = ""
            for ln in lines_u:
                if ln.startswith("active tab"):
                    active_line = ln
                    break
            on_youtube = "/youtube" in active_line or "/yt_results" in active_line or "/watch" in active_line
            on_amazon = "/amazon" in active_line or "/amz_results" in active_line
            on_dual = "/dual_targets" in active_line

            # Scenario 4: ambiguous prompt on multi-target page -> ask user
            if on_dual and "type that" in user_instr:
                return json.dumps({
                    "scope": "ask_user",
                    "target_element_ref": "",
                    "reason": "Two input targets exist (Product Search vs Order Tracking ID) with no clear referent.",
                    "confidence": 0.38,
                    "concrete_query": "",
                    "clarification_question": "Which box should I type into on Portal Dual Inputs?",
                    "options": ["Product Search", "Order Tracking ID"],
                    "status_line": "Clarifying target box on Portal Dual Inputs",
                })

            # Scenario 2: explicit "on google in a new tab" -> new_tab
            if "new tab" in user_instr or "google" in user_instr:
                topic = "machine learning explained for beginners" if "it_ref" in low_u else "headphones"
                return json.dumps({
                    "scope": "new_tab",
                    "target_element_ref": "e1",
                    "reason": "User explicitly requested external Google search in a new tab.",
                    "confidence": 0.96,
                    "concrete_query": topic,
                    "search_url": f"{base_url}/google",
                    "status_line": "Opening new tab: Google Search — tab 1",
                })

            # Scenario 5: stored preference changes Amazon search to new_tab
            if on_amazon and has_new_tab_pref:
                return json.dumps({
                    "scope": "new_tab",
                    "target_element_ref": "e1",
                    "reason": "Stored user preference specifies new_tab search for this site.",
                    "confidence": 0.94,
                    "concrete_query": "wireless mouse",
                    "search_url": f"{base_url}/google",
                    "status_line": "Using saved preference: opening new tab",
                })

            # Scenario 1 & Scenario 8 follow-ups on YouTube
            if on_youtube:
                if "second video" in low_u:
                    return json.dumps({
                        "scope": "in_page",
                        "target_element_ref": "e4",
                        "reason": "Follow-up refers to active YouTube results list.",
                        "confidence": 0.95,
                        "status_line": "Clicking second video inside YouTube — tab 0",
                    })
                if "go back" in low_u and "transformers" in low_u:
                    return json.dumps({
                        "scope": "in_page",
                        "target_element_ref": "e1",
                        "reason": "Return to previous page and search in YouTube search box.",
                        "confidence": 0.93,
                        "concrete_query": "transformers attention mechanism tutorial",
                        "status_line": "Going back & searching inside YouTube — tab 0",
                    })
                if "change it to" in low_u:
                    q = usr_prompt.split("to", 1)[1].splitlines()[0].strip()
                    return json.dumps({
                        "scope": "in_page",
                        "target_element_ref": "e1",
                        "reason": "User refined query via Change it.",
                        "confidence": 0.97,
                        "concrete_query": q,
                        "status_line": f"Updating query inside YouTube: {q}",
                    })
                if "related to ml" in low_u:
                    return json.dumps({
                        "scope": "in_page",
                        "target_element_ref": "e1",
                        "reason": "Active tab is YouTube with visible Search YouTube box [e1].",
                        "confidence": 0.96,
                        "concrete_query": "machine learning explained for beginners",
                        "status_line": "Searching inside YouTube — tab 0",
                    })
                return json.dumps({
                    "scope": "in_page",
                    "target_element_ref": "e1",
                    "reason": "Follow-up typing inside active YouTube tab.",
                    "confidence": 0.92,
                    "concrete_query": "deep learning fundamentals",
                    "status_line": "Searching inside YouTube — tab 0",
                })

            if on_amazon:
                return json.dumps({
                    "scope": "in_page",
                    "target_element_ref": "e1",
                    "reason": "Active tab is Amazon with Search Amazon box [e1].",
                    "confidence": 0.95,
                    "concrete_query": "headphones",
                    "status_line": "Searching inside Amazon — tab 0",
                })

            return json.dumps({
                "scope": "same_tab_navigate",
                "target_element_ref": "",
                "reason": "Opening requested URL.",
                "confidence": 0.9,
                "status_line": "Navigating to requested site",
            })

        # Main Planner JSON responses driven by resolved scope + context packet
        goal_line = low_u.splitlines()[0] if low_u else ""
        if "user goal: open youtube" in goal_line:
            return json.dumps({"workflow_spec": "Open YouTube", "tasks": [{
                "task_id": "1", "task_name": "Open YouTube", "required_tool": "browser_automation", "category": "BROWSER",
                "inputs": {"action": "open", "url": f"{base_url}/youtube", "post_condition": {"url_contains": "/youtube"}},
            }]})
        if "user goal: open amazon" in goal_line:
            return json.dumps({"workflow_spec": "Open Amazon", "tasks": [{
                "task_id": "1", "task_name": "Open Amazon", "required_tool": "browser_automation", "category": "BROWSER",
                "inputs": {"action": "open", "url": f"{base_url}/amazon", "post_condition": {"url_contains": "/amazon"}},
            }]})
        if "user goal: open login" in goal_line:
            return json.dumps({"workflow_spec": "Open Login", "tasks": [{
                "task_id": "1", "task_name": "Open Login", "required_tool": "browser_automation", "category": "BROWSER",
                "inputs": {"action": "open", "url": f"{base_url}/login", "post_condition": {"url_contains": "/login"}},
            }]})
        if "go back" in goal_line and "transformers" in goal_line:
            return json.dumps({"workflow_spec": "Back and search transformers", "tasks": [
                {"task_id": "1", "task_name": "Go back", "required_tool": "browser_automation", "category": "BROWSER",
                 "inputs": {"action": "go_back", "post_condition": {"url_contains": "/yt_results"}}},
                {"task_id": "2", "task_name": "Type transformers", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["1"],
                 "inputs": {"action": "type", "target": "Search YouTube", "value": "transformers"}},
                {"task_id": "3", "task_name": "Click Search Button", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["2"],
                 "inputs": {"action": "click", "target": "Search", "post_condition": {"url_contains": "search_query=transformers"}}},
            ]})
        if "second video" in goal_line:
            return json.dumps({"workflow_spec": "Open second video", "tasks": [{
                "task_id": "1", "task_name": "Open second video", "required_tool": "browser_automation", "category": "BROWSER",
                "inputs": {"action": "click", "target": "2. Deep Dive Second Video", "post_condition": {"url_contains": "v=2"}},
            }]})
        if '"scope": "new_tab"' in low_u or '"scope":"new_tab"' in low_u:
            q = "wireless mouse" if "wireless mouse" in goal_line else "machine learning explained for beginners"
            return json.dumps({"workflow_spec": "Search Google new tab", "tasks": [
                {"task_id": "1", "task_name": "Type Google Query", "required_tool": "browser_automation", "category": "BROWSER",
                 "inputs": {"action": "type", "target": "Search Google", "value": q}},
                {"task_id": "2", "task_name": "Click Google Search", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["1"],
                 "inputs": {"action": "click", "target": "Google Search", "post_condition": {"url_contains": "/google_results"}}},
            ]})
        if "headphones" in goal_line or ("search amazon" in low_u and "/amazon" in low_u):
            return json.dumps({"workflow_spec": "Search Amazon", "tasks": [
                {"task_id": "1", "task_name": "Type Amazon Query", "required_tool": "browser_automation", "category": "BROWSER",
                 "inputs": {"action": "type", "target": "Search Amazon", "value": "headphones"}},
                {"task_id": "2", "task_name": "Click Go", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["1"],
                 "inputs": {"action": "click", "target": "Go", "post_condition": {"url_contains": "k=headphones"}}},
            ]})
        # Default YouTube in_page search
        q = "deep learning fundamentals" if "deep learning" in low_u else "machine learning explained for beginners"
        return json.dumps({"workflow_spec": "Search YouTube", "tasks": [
            {"task_id": "1", "task_name": "Type YouTube Search", "required_tool": "browser_automation", "category": "BROWSER",
             "inputs": {"action": "type", "target": "Search YouTube", "value": q}},
            {"task_id": "2", "task_name": "Click Search", "required_tool": "browser_automation", "category": "BROWSER", "dependencies": ["1"],
             "inputs": {"action": "click", "target": "Search", "post_condition": {"url_contains": "/yt_results"}}},
        ]})

    return MockLLMProvider(responder=_respond)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.mark.asyncio
async def test_k3_k6_k7_eight_scenarios_5_runs_each_plus_electron_overlay():
    """
    Runs all 8 Step 5 scenarios x 5 iterations each (40 real browser runs), verifies < 300 ms
    Context+Memory overhead, and verifies real Electron overlay ScopeBanner + Tappable Clarification + Memory controls.
    """
    srv = _Srv(("127.0.0.1", 0), _MockSitesHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base_url = f"http://127.0.0.1:{srv.server_address[1]}"

    prov = _make_context_aware_provider(base_url)
    runs_per_scenario = 5
    counts = {f"scenario_{i}": 0 for i in range(1, 9)}
    cm_latencies_ms: list[float] = []

    try:
        for _run in range(runs_per_scenario):
            with tempfile.TemporaryDirectory(prefix="aether_k_run_") as td:
                mem_dir = Path(td) / ".aetherphoenix_memory"
                mem = PersistentMemoryStore(memory_dir=mem_dir)
                cm = ContextManager()
                adapter = BrowserAdapter(headless=True)
                try:
                    def _new_runner():
                        return LLMSupervisedRunner(
                            planner=LLMPlanner(prov),
                            adapter=adapter,
                            context_manager=cm,
                            memory_store=mem,
                            scope_resolver=LLMScopeResolver(prov),
                            cursor_wait_ms=5,
                        )

                    # Scenario 1: "open YouTube" -> "type something related to ML" -> in_page concrete query
                    r1a = await _new_runner().run("open YouTube")
                    r1b = await _new_runner().run("type something related to ML")
                    if r1a.ok and r1b.ok and r1b.scope_decision and r1b.scope_decision["scope"] == "in_page" and "/yt_results" in r1b.url and "machine" in r1b.url.lower():
                        counts["scenario_1"] += 1
                    if r1b.context_memory_ms is not None:
                        cm_latencies_ms.append(r1b.context_memory_ms)

                    # Scenario 2: "search it on Google in a new tab" -> opens new tab 2
                    r2 = await _new_runner().run("search it on Google in a new tab")
                    if r2.ok and r2.scope_decision and r2.scope_decision["scope"] == "new_tab" and "/google_results" in r2.url:
                        counts["scenario_2"] += 1

                    # Scenario 8: follow-ups ("now open the second video", "go back and search for transformers", "forget this ML")
                    await adapter.switch_tab(index=0)
                    r8a = await _new_runner().run("now open the second video")
                    r8b = await _new_runner().run("go back and search for transformers")
                    r8c = await _new_runner().run("forget this machine")
                    if r8a.ok and "v=2" in r8a.url and r8b.ok and "search_query=transformers" in r8b.url and r8c.ok and "Removed" in r8c.extracted_text:
                        counts["scenario_8"] += 1

                    # Scenario 3: "open Amazon" -> "type headphones" -> in_page
                    await adapter.open("about:blank")
                    r3a = await _new_runner().run("open Amazon")
                    r3 = await _new_runner().run("type headphones")
                    if r3.ok and r3.scope_decision and r3.scope_decision["scope"] == "in_page" and "k=headphones" in r3.url:
                        counts["scenario_3"] += 1

                    # Scenario 5: Simulate restart after user override preference -> changes Amazon behaviour to new_tab
                    await _new_runner().run("no, search in a new tab")
                    # Brand-new ContextManager + PersistentMemoryStore pointing at same folder
                    cm_restarted = ContextManager()
                    mem_restarted = PersistentMemoryStore(memory_dir=mem_dir)
                    await adapter.open(f"{base_url}/amazon")
                    r5 = await LLMSupervisedRunner(
                        planner=LLMPlanner(prov),
                        adapter=adapter,
                        context_manager=cm_restarted,
                        memory_store=mem_restarted,
                        scope_resolver=LLMScopeResolver(prov),
                        cursor_wait_ms=5,
                    ).run("type wireless mouse")
                    if r5.ok and r5.scope_decision and r5.scope_decision["scope"] == "new_tab" and "/google_results" in r5.url:
                        counts["scenario_5"] += 1
                    if r5.context_memory_ms is not None:
                        cm_latencies_ms.append(r5.context_memory_ms)

                    # Scenario 4: Ambiguous "type that" on dual-input page -> ask_user with tappable options
                    await adapter.open(f"{base_url}/dual_targets")
                    r4 = await _new_runner().run("type that")
                    if r4.status == "CLARIFYING" and r4.clarification and len(r4.clarification.options or []) == 2:
                        counts["scenario_4"] += 1

                    # Scenario 6: Manually delete .aetherphoenix_memory folder -> still works cleanly
                    shutil.rmtree(mem_dir, ignore_errors=True)
                    cm_empty = ContextManager()
                    mem_empty = PersistentMemoryStore(memory_dir=mem_dir)
                    await adapter.open("about:blank")
                    await LLMSupervisedRunner(
                        planner=LLMPlanner(prov),
                        adapter=adapter,
                        context_manager=cm_empty,
                        memory_store=mem_empty,
                        scope_resolver=LLMScopeResolver(prov),
                        cursor_wait_ms=5,
                    ).run("open YouTube")
                    r6 = await LLMSupervisedRunner(
                        planner=LLMPlanner(prov),
                        adapter=adapter,
                        context_manager=cm_empty,
                        memory_store=mem_empty,
                        scope_resolver=LLMScopeResolver(prov),
                        cursor_wait_ms=5,
                    ).run("type deep learning")
                    if r6.ok and "/yt_results" in r6.url:
                        counts["scenario_6"] += 1

                    # Scenario 7: Sensitive data & private logged-in page NEVER stored to memory files (grep test)
                    await _new_runner().run("open Login")
                    mem_empty.remember("session_fact", "password", "UltraSecretPw99", url=f"{base_url}/login")
                    mem_empty.remember("session_fact", "login_dump", "Secret Private Balance $99999", tags=["page_content"], url=f"{base_url}/login")
                    mem_empty.append_session_summary("Sensitive login otp=445566", url=f"{base_url}/login")
                    leaked = False
                    if mem_dir.exists():
                        for p in mem_dir.rglob("*"):
                            if p.is_file():
                                txt = p.read_text(encoding="utf-8")
                                if any(bad in txt for bad in ("UltraSecretPw99", "Secret Private Balance", "445566")):
                                    leaked = True
                    if not leaked:
                        counts["scenario_7"] += 1
                finally:
                    await adapter.close()

        # Verify real Electron overlay displays ScopeBanner + Tappable Clarification + Memory controls
        overlay_dir = ROOT / "overlay"
        electron_exe = overlay_dir / "node_modules" / "electron" / "dist" / "electron.exe"
        port = _free_port()
        svc = OverlayAPIService(token="ctx-smoke-tok")
        app = create_app(svc)
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
        loop = asyncio.get_running_loop()
        srv_task = loop.create_task(server.serve())
        proc = None
        try:
            for _ in range(40):
                if server.started:
                    break
                await asyncio.sleep(0.05)
            env = os.environ.copy()
            env.pop("ELECTRON_RUN_AS_NODE", None)
            env["AETHER_OVERLAY_API"] = f"http://127.0.0.1:{port}"
            env["AETHER_OVERLAY_TOKEN"] = "ctx-smoke-tok"
            proc = await asyncio.create_subprocess_exec(
                str(electron_exe), ".", "--smoke-context",
                cwd=str(overlay_dir), env=env,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            for _ in range(200):
                if svc.clients:
                    break
                await asyncio.sleep(0.05)
            assert svc.clients, "Electron overlay did not connect for context smoke"
            await svc.broadcast({
                "type": "scope_decision",
                "scope": "in_page",
                "status_line": "Searching inside YouTube — tab 0",
                "concrete_query": "machine learning explained for beginners",
            })
            await svc.broadcast({
                "type": "clarification",
                "question": "Which box should I type into?",
                "options": ["Product Search", "Order Tracking ID"],
            })
            out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=20.0)
            out_s = out_b.decode("utf-8", errors="replace")
            assert proc.returncode == 0, f"Electron context smoke failed: {out_s}\n{err_b.decode('utf-8', errors='replace')}"
            ctx_line = [ln for ln in out_s.splitlines() if ln.startswith("SMOKE_CONTEXT:")][0]
            ctx_ui = json.loads(ctx_line.split("SMOKE_CONTEXT:", 1)[1])
            assert "Searching inside YouTube" in ctx_ui["scopeBannerText"]
            assert ctx_ui["clarifyBtnCount"] == 2
            assert ctx_ui["memBtnText"] == "Mem: OFF"
        finally:
            if proc is not None and proc.returncode is None:
                proc.kill()
            for ws in list(svc.clients):
                try:
                    await ws.close()
                except Exception:
                    pass
            server.should_exit = True
            server.force_exit = True
            try:
                await asyncio.wait_for(srv_task, timeout=3.0)
            except BaseException:
                srv_task.cancel()

        cm_sorted = sorted(cm_latencies_ms)
        p50_cm = cm_sorted[len(cm_sorted) // 2] if cm_sorted else 0.0
        p95_cm = cm_sorted[int(0.95 * (len(cm_sorted) - 1))] if cm_sorted else 0.0
        summary = {
            "runs_per_scenario": runs_per_scenario,
            "scenario_pass_counts": counts,
            "context_memory_overhead_ms": {
                "n": len(cm_sorted),
                "p50": round(p50_cm, 2),
                "p95": round(p95_cm, 2),
                "max": round(max(cm_sorted) if cm_sorted else 0.0, 2),
                "budget": "< 300 ms",
                "pass": (p95_cm < 300.0),
            },
        }
        (ROOT / "docs" / "context_memory_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print("CONTEXT_MEMORY_SUMMARY:", json.dumps(summary))

        for k, v in counts.items():
            assert v == runs_per_scenario, f"{k} failed: {v}/{runs_per_scenario}"
        assert p95_cm < 300.0, f"Context+Memory overhead exceeded 300 ms budget: p95={p95_cm}"
    finally:
        srv.shutdown()
        srv.server_close()
