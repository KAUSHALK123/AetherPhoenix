import asyncio
import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from api.server import OverlayAPIService, create_app


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.mark.asyncio
async def test_e1_e2_d3_real_electron_overlay_smoke():
    """Launches the real Electron overlay against a live localhost token API and verifies E-1, E-2, D-3."""
    overlay_dir = Path("D:/PROJECTS/Major/overlay")
    electron_exe = overlay_dir / "node_modules" / "electron" / "dist" / "electron.exe"
    if not electron_exe.exists():
        pytest.fail(f"Electron binary missing at {electron_exe}")

    port = _free_port()
    token = "smoke-overlay-token-99"
    svc = OverlayAPIService(token=token)
    app = create_app(svc)

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    loop = asyncio.get_running_loop()
    server_task = loop.create_task(server.serve())

    proc = None
    try:
        # Wait briefly for uvicorn socket ready
        for _ in range(40):
            if server.started:
                break
            await asyncio.sleep(0.05)

        env = os.environ.copy()
        env.pop("ELECTRON_RUN_AS_NODE", None)
        env["AETHER_OVERLAY_API"] = f"http://127.0.0.1:{port}"
        env["AETHER_OVERLAY_TOKEN"] = token

        proc = await asyncio.create_subprocess_exec(
            str(electron_exe),
            ".",
            "--smoke",
            cwd=str(overlay_dir),
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        # Wait until WS client connects from Electron renderer (allow cold boot up to 10s)
        for _ in range(200):
            if svc.clients:
                break
            if proc.returncode is not None:
                break
            await asyncio.sleep(0.05)
        if not svc.clients:
            if proc.returncode is None:
                proc.terminate()
            out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=5.0)
            pytest.fail(
                f"Electron overlay did not connect to /ws (rc={proc.returncode}).\n"
                f"STDOUT:\n{out_b.decode('utf-8', errors='replace')}\n"
                f"STDERR:\n{err_b.decode('utf-8', errors='replace')}"
            )

        # Give smoke check ~350ms to capture initial collapsed bounds & blur before expanding on WS events
        await asyncio.sleep(0.35)

        # Broadcast live plan, action_log, and start an overlay confirmation future
        await svc.broadcast({
            "type": "plan",
            "steps": [{"step": 1, "task": "Click Submit Order", "tool": "BrowserAdapter"}],
        })
        entry = svc.controller.append_log(
            step=1, tool="BrowserAdapter", action="click", target="e4", result="SUCCESS"
        )
        await svc.controller.emit({"type": "action_log", "entry": entry.model_dump()})

        confirm_task = loop.create_task(
            svc.request_overlay_confirmation("Submit Order", "Final irreversible action", "HIGH")
        )

        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=20.0)
        stdout_s = stdout_b.decode("utf-8", errors="replace")
        stderr_s = stderr_b.decode("utf-8", errors="replace")
        assert proc.returncode == 0, f"Electron exited {proc.returncode}: {stdout_s}\n{stderr_s}"

        confirm_approved = await asyncio.wait_for(confirm_task, timeout=2.0)
        assert confirm_approved is True

        smoke_line = [ln for ln in stdout_s.splitlines() if ln.startswith("SMOKE_RESULT:")]
        assert smoke_line, f"Missing SMOKE_RESULT line in stdout: {stdout_s}"
        print(smoke_line[0])
        data = json.loads(smoke_line[0].split("SMOKE_RESULT:", 1)[1])

        assert data["ok"] is True
        assert data["alwaysOnTop"] is True
        assert 558 <= data["collapsedBounds"]["width"] <= 562
        assert 70 <= data["collapsedBounds"]["height"] <= 80
        assert 420 <= data["expandedBounds"]["height"] <= 440
        assert data["focusableAfterCollapsedBlur"] is False
        assert data["summonMs"] < 200.0
        assert data["stopMs"] < 500.0
        assert data["statusText"] == "stopped"
        assert "Click Submit Order" in data["planText"]
        assert data["logCount"] >= 1
        assert data["confirmVisible"] is True
        assert svc.controller.is_stopped is True
        assert svc.controller.status == "stopped"
    finally:
        if proc is not None and proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), timeout=3.0)
            except asyncio.TimeoutError:
                proc.kill()
        for ws in list(svc.clients):
            try:
                await ws.close()
            except Exception:
                pass
        server.should_exit = True
        server.force_exit = True
        try:
            await asyncio.wait_for(server_task, timeout=3.0)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            server_task.cancel()
            try:
                await server_task
            except BaseException:
                pass
