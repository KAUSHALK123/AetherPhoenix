import asyncio
import time
from datetime import datetime, timezone
from typing import Any, Callable, Coroutine

from pydantic import BaseModel, Field


class ActionLogEntry(BaseModel):
    """Structured action log item streamed to overlay / tests (D-2)."""

    step: int
    action: str
    target: str
    tool: str = "browser_automation"
    result: str = "ok"
    duration_ms: float = 0.0
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ExecutionController:
    """
    Coordinates Pause / Resume / Stop / Mid-Task Redirect (A-2, D-2, D-3, E-3)
    with deterministic timing telemetry (< 500 ms stop halt budget).
    """

    def __init__(
        self,
        on_event: Callable[[dict[str, Any]], Coroutine[Any, Any, None] | None] | None = None,
    ) -> None:
        self.status: str = "idle"  # idle | listening | thinking | acting | paused | done | failed | stopped
        self._pause_event = asyncio.Event()
        self._pause_event.set()
        self._stop_requested = False
        self._redirect_goal: str | None = None
        self._stop_requested_at: float | None = None
        self.stop_halt_ms: float | None = None
        self.action_log: list[ActionLogEntry] = []
        self.transcript: str = ""
        self.plan_summary: list[dict[str, str]] = []
        self._on_event = on_event

    def reset(self) -> None:
        self.status = "idle"
        self._pause_event.set()
        self._stop_requested = False
        self._redirect_goal = None
        self._stop_requested_at = None
        self.stop_halt_ms = None
        self.action_log = []

    @property
    def is_stopped(self) -> bool:
        return self._stop_requested

    @property
    def redirect_goal(self) -> str | None:
        return self._redirect_goal

    def pause(self) -> None:
        self._pause_event.clear()
        self.status = "paused"

    def resume(self) -> None:
        self._pause_event.set()
        if self.status == "paused":
            self.status = "acting"

    def stop(self) -> None:
        """Requests immediate stop/abort of active agent loop (D-3 / I-4)."""
        self._stop_requested = True
        self._stop_requested_at = time.perf_counter()
        self._pause_event.set()
        self.status = "stopped"

    def interrupt(self, new_goal: str | None = None) -> None:
        """Mid-task interrupt/redirect with optional new instruction (A-2)."""
        self._redirect_goal = new_goal.strip() if new_goal and new_goal.strip() else None
        self._stop_requested = True
        self._stop_requested_at = time.perf_counter()
        self._pause_event.set()
        self.status = "thinking" if self._redirect_goal else "stopped"

    def record_halted(self) -> float:
        if self._stop_requested_at is not None:
            self.stop_halt_ms = (time.perf_counter() - self._stop_requested_at) * 1000.0
            return self.stop_halt_ms
        return 0.0

    async def checkpoint(self) -> None:
        """Checks stop/interrupt and waits if paused (polled every 20ms while paused)."""
        if self._stop_requested:
            raise InterruptedError(self._redirect_goal or "Execution stopped by user")
        while not self._pause_event.is_set():
            if self._stop_requested:
                raise InterruptedError(self._redirect_goal or "Execution stopped by user")
            await asyncio.sleep(0.02)

    async def emit(self, payload: dict[str, Any]) -> None:
        if self._on_event is None:
            return
        res = self._on_event(payload)
        if asyncio.iscoroutine(res):
            await res

    def append_log(
        self,
        step: int,
        action: str,
        target: str,
        tool: str,
        result: str,
        duration_ms: float = 0.0,
    ) -> ActionLogEntry:
        entry = ActionLogEntry(
            step=step,
            action=action,
            target=target,
            tool=tool,
            result=result,
            duration_ms=duration_ms,
        )
        self.action_log.append(entry)
        return entry
