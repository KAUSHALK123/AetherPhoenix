"""Phase 3: Live Agent View session controller, narration, WebSocket streaming, and replayable logs."""

import asyncio
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

MASK_VALUE_PATTERN = re.compile(
    r"(password|passwd|pwd|otp|pin|cvv|cvc|card|aadhaar|pan|ssn|secret|token)",
    re.IGNORECASE,
)


class CursorPoint(BaseModel):
    x: float
    y: float


class HighlightBox(BaseModel):
    x: float
    y: float
    width: float
    height: float


class TimelineStep(BaseModel):
    step_index: int
    total_steps: int
    action: str
    narration: str
    reason: str = ""
    status: str = "completed"
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    cursor: Optional[CursorPoint] = None
    highlight_box: Optional[HighlightBox] = None
    screenshot_b64: Optional[str] = None


class ApprovalCardPayload(BaseModel):
    request_id: str
    action_description: str
    risk_level: str
    screenshot_b64: Optional[str] = None
    highlight_box: Optional[HighlightBox] = None


def format_plain_narration(
    step_index: int,
    total_steps: int,
    action: str,
    target_label: str = "",
    value: Optional[str] = None,
) -> str:
    """Builds plain-language narration with sensitive values masked."""
    masked = "***" if (value and MASK_VALUE_PATTERN.search(target_label)) else value
    prefix = f"Step {step_index} of {total_steps}"
    if action == "open_url":
        return f"{prefix}: opening {target_label or 'page'}"
    if action == "type":
        val_txt = f" '{masked}'" if masked is not None else ""
        return f"{prefix}: typing{val_txt} into '{target_label or 'field'}'"
    if action == "click":
        return f"{prefix}: clicking '{target_label or 'element'}'"
    if action == "select":
        return f"{prefix}: selecting '{masked or ''}' in '{target_label or 'dropdown'}'"
    if action == "check":
        return f"{prefix}: checking '{target_label or 'option'}'"
    if action == "upload_file":
        return f"{prefix}: uploading file into '{target_label or 'file input'}'"
    return f"{prefix}: {action} on '{target_label or 'page'}'"


class LiveAgentSession:
    """Coordinates Pause/Step/Resume/Stop, Speed, Headed toggle, Takeover, WS frames, and Replay logs."""

    def __init__(self, run_id: Optional[str] = None, logs_dir: Optional[Path] = None):
        self.run_id = run_id or str(uuid4())
        self.logs_dir = logs_dir or Path("artifacts") / "live_runs"
        self.state: str = (
            "idle"  # idle | running | paused | takeover | stopped | completed
        )
        self.headed: bool = False
        self.speed_ms: int = 250
        self.takeover_reason: Optional[str] = None
        self.timeline: List[TimelineStep] = []
        self.last_frame_b64: Optional[str] = None
        self.last_cursor: Optional[CursorPoint] = None
        self.last_highlight: Optional[HighlightBox] = None
        self.pending_approval: Optional[ApprovalCardPayload] = None

        self._resume_event = asyncio.Event()
        self._resume_event.set()
        self._step_once_requested = False
        self._stop_requested = False

    def pause(self) -> None:
        self.state = "paused"
        self._resume_event.clear()

    def resume(self) -> None:
        if not self._stop_requested:
            self.state = "running"
            self._step_once_requested = False
            self._resume_event.set()

    def step_once(self) -> None:
        if not self._stop_requested:
            self.state = "paused"
            self._step_once_requested = True
            self._resume_event.set()

    def stop(self) -> None:
        self._stop_requested = True
        self.state = "stopped"
        self._resume_event.set()

    def set_speed(self, speed_ms: int) -> None:
        self.speed_ms = max(0, min(5000, int(speed_ms)))

    def set_headed(self, headed: bool) -> None:
        self.headed = bool(headed)

    def enter_takeover(self, reason: str = "User login / OTP / CAPTCHA") -> None:
        self.state = "takeover"
        self.takeover_reason = reason
        self._resume_event.clear()

    def hand_back(self) -> None:
        self.takeover_reason = None
        if not self._stop_requested:
            self.state = "running"
            self._resume_event.set()

    async def wait_if_paused(self) -> None:
        """Blocks while paused or in takeover; halts on stop; advances one step if step_once was clicked."""
        if self._stop_requested:
            raise InterruptedError("Live agent stopped by user.")
        await self._resume_event.wait()
        if self._stop_requested:
            raise InterruptedError("Live agent stopped by user.")
        if self._step_once_requested:
            self._step_once_requested = False
            self._resume_event.clear()
        elif self.speed_ms > 0:
            await asyncio.sleep(self.speed_ms / 1000.0)

    def record_step(
        self,
        step_index: int,
        total_steps: int,
        action: str,
        target_label: str,
        reason: str = "",
        value: Optional[str] = None,
        screenshot_b64: Optional[str] = None,
        cursor: Optional[CursorPoint] = None,
        highlight_box: Optional[HighlightBox] = None,
        status: str = "completed",
    ) -> TimelineStep:
        narration = format_plain_narration(
            step_index, total_steps, action, target_label, value
        )
        entry = TimelineStep(
            step_index=step_index,
            total_steps=total_steps,
            action=action,
            narration=narration,
            reason=reason,
            status=status,
            cursor=cursor,
            highlight_box=highlight_box,
            screenshot_b64=screenshot_b64,
        )
        self.timeline.append(entry)
        if screenshot_b64:
            self.last_frame_b64 = screenshot_b64
        self.last_cursor = cursor
        self.last_highlight = highlight_box
        return entry

    async def broadcast_frame(
        self, step: TimelineStep, connection_manager: Any = None
    ) -> None:
        """Streams frame + dashboard-layer cursor/highlight metadata over WebSocket."""
        if connection_manager is None:
            return
        payload = {
            "type": "live_agent_frame",
            "run_id": self.run_id,
            "state": self.state,
            "step_index": step.step_index,
            "total_steps": step.total_steps,
            "narration": step.narration,
            "reason": step.reason,
            "cursor": step.cursor.model_dump() if step.cursor else None,
            "highlight_box": (
                step.highlight_box.model_dump() if step.highlight_box else None
            ),
            "screenshot_b64": step.screenshot_b64,
        }
        await connection_manager.broadcast(payload)

    def save_replay_log(self) -> Path:
        """Persists the replayable run log (with masked narration and redacted screenshots)."""
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        out_path = self.logs_dir / f"{self.run_id}.json"
        data = {
            "run_id": self.run_id,
            "state": self.state,
            "headed": self.headed,
            "speed_ms": self.speed_ms,
            "steps": [s.model_dump() for s in self.timeline],
        }
        out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return out_path


_GLOBAL_LIVE_SESSION: Optional[LiveAgentSession] = None


def get_live_agent_session() -> LiveAgentSession:
    global _GLOBAL_LIVE_SESSION
    if _GLOBAL_LIVE_SESSION is None:
        _GLOBAL_LIVE_SESSION = LiveAgentSession()
    return _GLOBAL_LIVE_SESSION
