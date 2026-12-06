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
        "last_cursor": session.last_cursor.model_dump() if session.last_cursor else None,
        "last_highlight": session.last_highlight.model_dump() if session.last_highlight else None,
        "pending_approval": session.pending_approval.model_dump() if session.pending_approval else None,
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
        raise HTTPException(status_code=400, detail=f"Unsupported live control command: {req.command}")
    return {"ok": True, "state": session.state, "headed": session.headed, "speed_ms": session.speed_ms}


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
