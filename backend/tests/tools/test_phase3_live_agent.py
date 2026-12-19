"""Phase 3 tests for LiveAgentSession, WebSocket frame streaming, replay logs, and UI-aware approval wait."""

import asyncio
import json
from uuid import uuid4

import pytest
from shared.contracts.permission import PermissionType

from app.core.config import settings
from app.core.permissions.manager import PermissionManager
from app.tools.browser.live_session import (
    CursorPoint,
    HighlightBox,
    LiveAgentSession,
    format_plain_narration,
)


def test_live_agent_flag_defaults_to_off():
    assert settings.LIVE_AGENT_VIEW_ENABLED is False


def test_plain_narration_masks_sensitive_values():
    txt = format_plain_narration(3, 8, "type", "Full Name", "Alice")
    assert txt == "Step 3 of 8: typing 'Alice' into 'Full Name'"
    secret = format_plain_narration(4, 8, "type", "Password", "supersecret")
    assert "supersecret" not in secret
    assert "***" in secret


@pytest.mark.asyncio
async def test_pause_step_resume_takeover_stop_and_replay_log(tmp_path):
    sess = LiveAgentSession(run_id="run-p3", logs_dir=tmp_path)
    sess.set_speed(0)
    sess.set_headed(True)
    assert sess.headed is True

    # Pause + step once
    sess.pause()
    sess.step_once()
    await sess.wait_if_paused()  # advances 1 step then clears resume event

    # Takeover + hand_back
    sess.enter_takeover("CAPTCHA challenge")
    assert sess.state == "takeover"
    sess.hand_back()
    assert sess.state == "running"

    # Broadcast frame & save replay log
    sent = []

    class DummyCM:
        async def broadcast(self, payload):
            sent.append(payload)

    step = sess.record_step(
        1,
        2,
        "click",
        "Sign In",
        reason="Submit login",
        cursor=CursorPoint(x=100, y=200),
        highlight_box=HighlightBox(x=80, y=180, width=40, height=40),
    )
    await sess.broadcast_frame(step, DummyCM())
    assert len(sent) == 1
    assert sent[0]["type"] == "live_agent_frame"
    assert sent[0]["cursor"] == {"x": 100.0, "y": 200.0}

    log_path = sess.save_replay_log()
    loaded = json.loads(log_path.read_text(encoding="utf-8"))
    assert loaded["run_id"] == "run-p3"
    assert len(loaded["steps"]) == 1

    sess.stop()
    with pytest.raises(InterruptedError):
        await sess.wait_if_paused()


@pytest.mark.asyncio
async def test_approval_aborts_immediately_when_no_ui_connected():
    pm = PermissionManager(auto_approve_low_risk=False)
    pm.abort_if_no_ui = True
    pm.ui_connected_checker = lambda: False

    res = pm.check_permission(
        action="BrowserTypedAction: click",
        permission_type=PermissionType.BROWSER_ACCESS,
        context={"risk_level": "HIGH"},
        workflow_id=uuid4(),
        task_id=uuid4(),
    )
    approved = await asyncio.wait_for(res, timeout=2.0)
    assert approved is False


@pytest.mark.asyncio
async def test_run_live_browser_endpoint_streams_frames_and_cursor():
    from app.api.endpoints.live_agent import RunBrowserRequest, run_live_browser
    from app.tools.browser.controller import get_browser_controller
    from app.tools.browser.live_session import get_live_agent_session
    from tests.fixtures.site.server import start_fixture_server

    server, base_url = start_fixture_server()
    sess = get_live_agent_session()
    sess.timeline.clear()
    sess.last_frame_b64 = None
    sess.set_speed(0)

    try:
        res = await run_live_browser(
            RunBrowserRequest(
                url=f"{base_url}/login.html",
                selector="button[type='submit']",
                interaction_action="click",
                headed=False,
            )
        )
        assert res["ok"] is True
        assert res["steps"] >= 2
        assert sess.last_frame_b64 is not None
        assert sess.last_cursor is not None
        assert sess.last_highlight is not None
    finally:
        ctrl = get_browser_controller()
        await ctrl.close_session()
        server.shutdown()
