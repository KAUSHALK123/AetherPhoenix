from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


PTTState = Literal["IDLE", "ARMED", "LISTENING", "STOPPING", "TRANSCRIBING", "NORMALIZED"]


@dataclass
class PTTStateMachine:
    hold_threshold_ms: int = 300
    max_duration_ms: int = 60000
    min_speech_ms: int = 300
    state: PTTState = "IDLE"
    mic_open: bool = False
    recordings_count: int = 0
    _keydown_ms: float | None = None

    def on_keydown(self, now_ms: float, is_repeat: bool = False, text_box_empty: bool = True) -> dict:
        if is_repeat or not text_box_empty:
            return {"state": self.state, "insert_space": False}
        if self.state == "IDLE":
            self.state = "ARMED"
            self._keydown_ms = now_ms
            self.mic_open = True  # pre-roll buffer armed
        elif self.state == "ARMED" and self._keydown_ms is not None:
            if (now_ms - self._keydown_ms) >= self.hold_threshold_ms:
                self.state = "LISTENING"
        return {"state": self.state, "insert_space": False}

    def tick(self, now_ms: float) -> PTTState:
        if self.state == "ARMED" and self._keydown_ms is not None:
            if (now_ms - self._keydown_ms) >= self.hold_threshold_ms:
                self.state = "LISTENING"
        elif self.state == "LISTENING" and self._keydown_ms is not None:
            if (now_ms - self._keydown_ms) >= self.max_duration_ms:
                self.on_keyup(now_ms)
        return self.state

    def on_keyup(self, now_ms: float) -> dict:
        if self.state == "IDLE":
            return {"state": "IDLE", "insert_space": False, "recorded": False}
        held_ms = (now_ms - self._keydown_ms) if self._keydown_ms is not None else 0.0
        self._keydown_ms = None
        self.mic_open = False
        if held_ms < self.hold_threshold_ms:
            self.state = "IDLE"
            return {"state": "IDLE", "insert_space": True, "recorded": False}
        self.state = "IDLE"
        self.recordings_count += 1
        return {"state": "IDLE", "insert_space": False, "recorded": True, "held_ms": held_ms}

    def on_blur_or_escape(self) -> dict:
        self._keydown_ms = None
        self.mic_open = False
        self.state = "IDLE"
        return {"state": "IDLE", "cancelled": True, "mic_open": False}
