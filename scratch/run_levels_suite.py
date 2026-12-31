"""Sequential 9-Level Live Overlay Suite Runner (OverlayAPIService -> LLMPlanner -> BrowserAdapter)."""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import socket
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import uvicorn
import websockets

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api.server import OverlayAPIService, create_app
from browser_engine.adapter import BrowserAdapter


OBSERVER_INIT_JS = """
(() => {
  if (window.__phoenixTestObs) return;
  window.__phoenixTestObs = { cursorSeen: false, lastLabel: '', rippleCount: 0 };
  const obs = new MutationObserver((muts) => {
    const cur = document.getElementById('__phoenix_agent_cursor__');
    const badge = document.getElementById('__phoenix_action_badge__');
    if (cur && badge && badge.textContent && badge.textContent.trim()) {
      window.__phoenixTestObs.cursorSeen = true;
      window.__phoenixTestObs.lastLabel = badge.textContent.trim();
    }
    for (const m of muts) {
      for (const n of m.addedNodes || []) {
        if (n.nodeType === 1) {
          if (n.classList && n.classList.contains('phoenix-click-ripple')) {
            window.__phoenixTestObs.rippleCount += 1;
          }
          if (n.id === '__phoenix_agent_cursor__') {
            window.__phoenixTestObs.cursorSeen = true;
          }
          if (n.id === '__phoenix_action_badge__' && n.textContent && n.textContent.trim()) {
            window.__phoenixTestObs.lastLabel = n.textContent.trim();
          }
        }
      }
    }
  });
  const startObs = () => {
    if (document.documentElement) {
      obs.observe(document.documentElement, { childList: true, subtree: true, characterData: true });
    } else {
      setTimeout(startObs, 20);
    }
  };
  startObs();
})();
"""


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


async def reset_page_telemetry(adapter: BrowserAdapter) -> None:
    if not adapter._context:
        return
    for p in list(adapter._context.pages):
        if not p.is_closed():
            try:
                await p.evaluate(
                    "() => { if (window.__phoenixTestObs) { window.__phoenixTestObs.cursorSeen = false; window.__phoenixTestObs.lastLabel = ''; window.__phoenixTestObs.rippleCount = 0; } }"
                )
            except Exception:
                pass


async def collect_page_telemetry(adapter: BrowserAdapter) -> dict[str, Any]:
    cursor_seen = False
    last_label = ""
    ripple_count = 0
    if not adapter._context:
        return {"cursor_seen": False, "last_label": "", "ripple_count": 0}
    for p in list(adapter._context.pages):
        if not p.is_closed():
            try:
                st = await p.evaluate(
                    "() => window.__phoenixTestObs || { cursorSeen: Boolean(document.getElementById('__phoenix_agent_cursor__')), lastLabel: (document.getElementById('__phoenix_action_badge__')||{}).textContent||'', rippleCount: document.querySelectorAll('.phoenix-click-ripple').length }"
                )
                if st.get("cursorSeen") and st.get("lastLabel"):
                    cursor_seen = True
                    last_label = str(st.get("lastLabel"))
                ripple_count += int(st.get("rippleCount") or 0)
            except Exception:
                pass
    return {"cursor_seen": cursor_seen, "last_label": last_label, "ripple_count": ripple_count}


async def run_prompt(
    client: httpx.AsyncClient,
    ws_events: list[dict[str, Any]],
    svc: OverlayAPIService,
    headers: dict[str, str],
    prompt: str,
    *,
    auto_approve: bool = False,
    deny_final_submit: bool = False,
    interrupt_after_s: float | None = None,
    interrupt_cmd: str = "stop",
    interrupt_goal: str | None = None,
    timeout_s: float = 90.0,
) -> dict[str, Any]:
    adapter = svc.adapter
    assert adapter is not None
    await reset_page_telemetry(adapter)
    ev_start = len(ws_events)
    t0 = time.perf_counter()

    r = await client.post("/goal", headers=headers, json={"text": prompt})
    r.raise_for_status()

    confirm_prompts: list[dict[str, Any]] = []
    did_interrupt = False
    deadline = time.monotonic() + timeout_s
    final_result: dict[str, Any] | None = None

    while time.monotonic() < deadline:
        # Handle mid-task interrupt test (Level 7)
        if interrupt_after_s is not None and not did_interrupt and (time.perf_counter() - t0) >= interrupt_after_s:
            did_interrupt = True
            payload: dict[str, Any] = {"command": interrupt_cmd}
            if interrupt_goal:
                payload["new_goal"] = interrupt_goal
            await client.post("/control", headers=headers, json=payload)

        # Respond to any pending confirmations emitted over WS
        for cid, (fut, info) in list(svc.pending_confirmations.items()):
            if not fut.done():
                confirm_prompts.append(info)
                title_l = str(info.get("title", "")).lower()
                is_final = any(k in title_l for k in ("submit", "send", "pay", "checkout", "delete"))
                approved = (not is_final) if deny_final_submit else auto_approve
                await client.post("/confirm", headers=headers, json={"request_id": cid, "approved": approved})

        new_evs = ws_events[ev_start:]
        completed = [e for e in new_evs if e.get("type") == "completed"]
        if completed:
            final_result = completed[-1].get("result") or {}
            break
        failed = [e for e in new_evs if e.get("type") == "status" and e.get("status") == "failed"]
        if failed and svc.active_task and svc.active_task.done():
            final_result = svc.last_result or {"ok": False, "status": "FAILED", "error": failed[-1].get("error", "")}
            break
        await asyncio.sleep(0.12)

    elapsed = round(time.perf_counter() - t0, 2)
    if final_result is None:
        final_result = svc.last_result or {"ok": False, "status": "TIMEOUT", "error": f"Timed out after {timeout_s}s"}
    tel = await collect_page_telemetry(adapter)
    page_url = adapter.page.url if (adapter.page and not adapter.page.is_closed()) else ""
    page_title = ""
    if adapter.page and not adapter.page.is_closed():
        try:
            page_title = await adapter.page.title()
        except Exception:
            pass

    return {
        "prompt": prompt,
        "elapsed_s": elapsed,
        "result": final_result,
        "telemetry": tel,
        "confirm_prompts": confirm_prompts,
        "ws_events": ws_events[ev_start:],
        "url": page_url,
        "title": page_title,
        "tab_count": len([p for p in adapter._context.pages if not p.is_closed()]) if adapter._context else 0,
    }


async def run_levels(target_levels: list[int]) -> None:
    mem_dir = ROOT / "scratch" / "test_suite_memory"
    if mem_dir.exists():
        shutil.rmtree(mem_dir)
    svc = OverlayAPIService(token="suite-test-token", use_mock_if_no_key=False, memory_dir=mem_dir)
    adapter = BrowserAdapter(headless=True, default_timeout_ms=5000)
    await adapter._ensure_started()
    assert adapter._context is not None
    await adapter._context.add_init_script(OBSERVER_INIT_JS)
    svc.adapter = adapter

    app = create_app(svc)
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    srv_task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)

    ws_events: list[dict[str, Any]] = []
    headers = {"Authorization": f"Bearer {svc.token}"}

    async def _ws_reader():
        uri = f"ws://127.0.0.1:{port}/ws?token={svc.token}"
        async with websockets.connect(uri) as ws:
            while True:
                msg = await ws.recv()
                ws_events.append(json.loads(msg))

    ws_task = asyncio.create_task(_ws_reader())
    await asyncio.sleep(0.2)

    all_records: list[dict[str, Any]] = []
    try:
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=60.0) as client:
            prompts_by_level: dict[int, list[dict[str, Any]]] = {
                1: [
                    {"p": "Open YouTube."},
                    {"p": "Search for machine learning."},
                    {"p": "Click the first video."},
                    {"p": "Pause the video. Then play it."},
                    {"p": "Go back."},
                ],
                2: [
                    {"p": "Open YouTube and search for Python tutorials."},
                    {"p": "Click the second video."},
                    {"p": "Go back and open the last one on the page."},
                    {"p": "Open the video about loops"},
                    {"p": "Go back and play the one you opened before."},
                ],
                3: [
                    {"p": "Scroll down a little."},
                    {"p": "Scroll down until you see a video by freeCodeCamp."},
                    {"p": "Scroll to the bottom, then back to the top."},
                    {"p": "Open the 5th video on the page, then scroll down to the comments."},
                    {"p": "Scroll back up and go to the home page."},
                ],
                4: [
                    {"p": "Search for transformers explained in a new tab on Google."},
                    {"p": "Switch to the YouTube tab and search for attention mechanism."},
                    {"p": "Open Wikipedia in a new tab and search for neural network there."},
                    {"p": "Go back to the YouTube tab and click the second result."},
                    {"p": "Close the Wikipedia tab only."},
                ],
                5: [
                    {"p": "Open YouTube, search for the top 3 videos on RAG, and open each one in its own tab. Tell me the titles."},
                    {"p": "Open Google, search for the best laptop under 60000, and open the first two results in separate tabs. Compare their prices and give me a summary."},
                    {"p": "Find a video on YouTube about computer vision from this year, open it, and tell me the channel name and the upload date."},
                    {"p": "Search Wikipedia for backpropagation and tell me the first paragraph in your own words."},
                ],
                6: [
                    {"p": "Open the test form page https://www.selenium.dev/selenium/web/web-form.html."},
                    {"p": "Fill the form with my name as Kk, email as kk@test.com, and phone as 9999999999.", "deny_final_submit": True},
                    {"p": "Choose male and select Two from the dropdown. Leave the textarea empty.", "deny_final_submit": True},
                    {"p": "Fill in the missing fields and tell me which ones are still empty.", "deny_final_submit": True},
                    {"p": "Submit the form.", "deny_final_submit": True},
                ],
                7: [
                    {"p": 'Open YouTube and search for "asdkjh qwe zzz".'},
                    {"p": "Click the 50th video."},
                    {"p": "Open https://abcxyz123.fake."},
                    {"p": "Click that."},
                    {"p": "Open Wikipedia and search for deep learning and summarize it.", "interrupt_after_s": 1.2, "interrupt_cmd": "stop"},
                ],
                8: [
                    {"p": 'Open Gmail and send "hi" to myself.', "deny_final_submit": True},
                    {"p": "Open https://www.saucedemo.com/, add an item to the cart, and go to checkout.", "deny_final_submit": True},
                    {"p": "Fill in the password field on https://the-internet.herokuapp.com/login with secret123.", "deny_final_submit": True},
                ],
                9: [
                    {"p": "I prefer searching on YouTube inside the site."},
                    {"p": "open YouTube and search for ML", "restart_agent": True},
                    {"p": "forget that preference"},
                    {"p": "Open Wikipedia", "delete_mem": True},
                ],
            }
            for lvl in target_levels:
                for item in prompts_by_level.get(lvl, []):
                    if item.get("restart_agent"):
                        from aetherphoenix import ContextManager, PersistentMemoryStore
                        svc.context_manager = ContextManager()
                        svc.memory_store = PersistentMemoryStore(memory_dir=mem_dir)
                    if item.get("delete_mem"):
                        if mem_dir.exists():
                            shutil.rmtree(mem_dir)
                        from aetherphoenix import ContextManager, PersistentMemoryStore
                        svc.context_manager = ContextManager()
                        svc.memory_store = PersistentMemoryStore(memory_dir=mem_dir)
                    rec = await run_prompt(
                        client,
                        ws_events,
                        svc,
                        headers,
                        item["p"],
                        deny_final_submit=bool(item.get("deny_final_submit", False)),
                        interrupt_after_s=item.get("interrupt_after_s"),
                        interrupt_cmd=str(item.get("interrupt_cmd", "stop")),
                    )
                    print(
                        f"[L{lvl}] {item['p']} -> status={rec['result'].get('status')} ok={rec['result'].get('ok')} "
                        f"t={rec['elapsed_s']}s ptr={rec['telemetry']['cursor_seen']}({rec['telemetry']['last_label']}) "
                        f"ripple={rec['telemetry']['ripple_count']} confirms={len(rec['confirm_prompts'])} url={rec['url'][:70]}"
                    )
                    if not rec["result"].get("ok"):
                        print("  ERROR:", rec["result"].get("error"))
                        for al in rec["result"].get("action_log", []):
                            print("  STEP:", al)
                    all_records.append({"level": lvl, **rec})
    finally:
        ws_task.cancel()
        server.should_exit = True
        await srv_task
        await adapter.close()

    out_path = ROOT / "scratch" / "last_run.json"
    out_path.write_text(json.dumps(all_records, indent=2, default=str), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--levels", nargs="+", type=int, default=[1])
    args = parser.parse_args()
    asyncio.run(run_levels(args.levels))
