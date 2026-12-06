"""API endpoints for Live Agent View controls, status, and replayable run logs."""

import json
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.tools.browser.live_session import get_live_agent_session

router = APIRouter()


class LiveControlRequest(BaseModel):
    command: str  # pause | step | resume | stop | speed | headed | takeover | hand_back
    speed_ms: Optional[int] = None
    headed: Optional[bool] = None
    reason: Optional[str] = None


class RunBrowserRequest(BaseModel):
    url: str
    selector: Optional[str] = None
    interaction_action: str = "click"
    value: Optional[str] = None
    workflow_id: Optional[str] = None
    headed: Optional[bool] = None


@router.get("/status")
async def get_live_status():
    session = get_live_agent_session()
    return {
        "run_id": session.run_id,
        "state": session.state,
        "headed": session.headed,
        "speed_ms": session.speed_ms,
        "takeover_reason": session.takeover_reason,
        "last_frame_b64": session.last_frame_b64,
        "last_cursor": (
            session.last_cursor.model_dump() if session.last_cursor else None
        ),
        "last_highlight": (
            session.last_highlight.model_dump() if session.last_highlight else None
        ),
        "pending_approval": (
            session.pending_approval.model_dump() if session.pending_approval else None
        ),
        "timeline": [s.model_dump() for s in session.timeline],
    }


@router.post("/control")
async def control_live_agent(req: LiveControlRequest):
    session = get_live_agent_session()
    cmd = req.command.lower().strip()
    if cmd == "pause":
        session.pause()
    elif cmd == "step":
        session.step_once()
    elif cmd == "resume":
        session.resume()
    elif cmd == "stop":
        session.stop()
    elif cmd == "speed" and req.speed_ms is not None:
        session.set_speed(req.speed_ms)
    elif cmd == "headed" and req.headed is not None:
        session.set_headed(req.headed)
    elif cmd == "takeover":
        session.enter_takeover(req.reason or "User login / OTP / CAPTCHA")
    elif cmd == "hand_back":
        session.hand_back()
    else:
        raise HTTPException(
            status_code=400, detail=f"Unsupported live control command: {req.command}"
        )
    return {
        "ok": True,
        "state": session.state,
        "headed": session.headed,
        "speed_ms": session.speed_ms,
    }


@router.post("/run-browser")
async def run_live_browser(req: RunBrowserRequest):
    """Drives Playwright to navigate (and optionally interact) while streaming live frames + cursor."""
    from app.tools.browser.controller import BrowserController
    from app.tools.browser.interface import BrowserAdapter

    session = get_live_agent_session()
    if req.headed is not None:
        session.set_headed(req.headed)
    session.state = "running"

    controller = BrowserController(permission_manager=False)
    adapter = BrowserAdapter(controller=controller)
    try:
        await controller.start_session(
            workflow_id=req.workflow_id,
            headless=not session.headed,
            persistent=False,
        )

        nav_res = await controller.navigate(
            req.url, timeout_ms=30000.0, workflow_id=req.workflow_id
        )
        if not nav_res.success:
            session.state = "stopped"
            return {"ok": False, "error": nav_res.error, "steps": len(session.timeline)}

        await adapter._emit_live_frame(
            "open_url",
            req.url,
            reason=f"Navigated to {req.url}",
            total_steps=2 if req.selector else 1,
        )

        if req.selector:
            inter_res = await controller.interact(
                selector=req.selector,
                action=req.interaction_action,
                value=req.value,
                timeout_ms=10000.0,
                workflow_id=req.workflow_id,
            )
            await adapter._emit_live_frame(
                req.interaction_action,
                req.selector,
                reason=f"{req.interaction_action} on {req.selector}",
                value=req.value,
                selector=req.selector,
                total_steps=2,
            )
            if not inter_res.success:
                return {
                    "ok": False,
                    "url": req.url,
                    "error": inter_res.error,
                    "steps": len(session.timeline),
                }

        session.state = "completed"
        return {"ok": True, "url": req.url, "steps": len(session.timeline)}
    finally:
        await controller.close_session()


@router.get("/runs")
async def list_replay_runs():
    session = get_live_agent_session()
    if not session.logs_dir.exists():
        return {"runs": []}
    runs = sorted([p.stem for p in session.logs_dir.glob("*.json")], reverse=True)
    return {"runs": runs}


@router.get("/runs/{run_id}")
async def get_replay_run(run_id: str):
    session = get_live_agent_session()
    target = session.logs_dir / f"{run_id}.json"
    if not target.exists():
        raise HTTPException(status_code=404, detail="Replay run not found")
    return json.loads(target.read_text(encoding="utf-8"))
