import asyncio
import json
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from api.server import OverlayAPIService, create_app
from browser_engine.cdp_attach import (
    attach_to_cdp_browser,
    find_chromium_binary,
    launch_throwaway_cdp_browser,
    list_open_tabs,
)
from llm_planner.demo_fix1 import start_demo_server


def test_e3_overlay_api_token_auth_and_endpoints(tmp_path):
    svc = OverlayAPIService(token="secret-test-token-123")
    app = create_app(svc)
    client = TestClient(app)

    # Health is reachable
    assert client.get("/health").status_code == 200

    # Missing/wrong token MUST be rejected with 401
    assert client.get("/status").status_code == 401
    assert client.get("/status", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.post("/goal", json={"text": "open example.com"}).status_code == 401
    assert client.post("/control", json={"command": "stop"}).status_code == 401

    headers = {"Authorization": "Bearer secret-test-token-123"}

    # Authorized status
    st = client.get("/status", headers=headers)
    assert st.status_code == 200
    assert st.json()["status"] == "idle"

    # WebSocket rejects bad token, accepts valid token
    with pytest.raises(Exception):
        with client.websocket_connect("/ws?token=bad"):
            pass
    with client.websocket_connect("/ws?token=secret-test-token-123") as ws:
        hello = ws.receive_json()
        assert hello["type"] == "status"

    # Emergency stop control & reaction timing
    ctrl = client.post("/control", headers=headers, json={"command": "stop"})
    assert ctrl.status_code == 200 and ctrl.json()["status"] == "stopped"


@pytest.mark.asyncio
async def test_e4_cdp_attach_throwaway_profile_and_list_tabs():
    if not find_chromium_binary():
        pytest.skip("No Chrome/Edge/Brave binary installed on host for CDP launch")

    srv, base_url = start_demo_server()
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    prof_dir = tempfile.mkdtemp(prefix="phoenix_cdp_test_")
    proc, cdp_url, _ = launch_throwaway_cdp_browser(port=port, user_data_dir=prof_dir, headless=True)
    adapter = None
    try:
        # Wait up to 8s for CDP endpoint to respond
        ready = False
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"{cdp_url}/json/version", timeout=1) as resp:
                    if resp.status == 200:
                        ready = True
                        break
            except Exception:
                await asyncio.sleep(0.2)
        assert ready, f"CDP port {port} did not become ready"

        adapter = await attach_to_cdp_browser(cdp_url)
        await adapter.open(f"{base_url}/form")
        tabs = await list_open_tabs(cdp_url, adapter=adapter)
        assert len(tabs) >= 1
        assert any("/form" in t["url"] for t in tabs)
    finally:
        if adapter and adapter._pw:
            try:
                await adapter._pw.stop()
            except Exception:
                pass
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        srv.shutdown()
        srv.server_close()
        shutil.rmtree(prof_dir, ignore_errors=True)
