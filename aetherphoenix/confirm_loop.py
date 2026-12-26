from __future__ import annotations

import re
from typing import Any, Literal


ConfirmMode = Literal["always", "ambiguous", "never"]


class ConfirmLoop:
    """
    "Is this the one?" confirmation loop for clicking content items (videos, products, results).
    Guarantees 0 clicks before explicit 'yes' when confirm_item_clicks='always'.
    """

    def __init__(
        self,
        candidates: list[dict[str, Any]],
        mode: ConfirmMode = "always",
    ) -> None:
        self.candidates = list(candidates)
        self.mode = mode
        self.cursor = 0
        self.rejected_indices: list[int] = []
        self.cancelled = False
        self.confirmed_item: dict[str, Any] | None = None

    def should_auto_click(self, clear_winner: bool = False) -> bool:
        if self.mode == "never":
            return True
        if self.mode == "ambiguous" and clear_winner:
            return True
        return False

    def current(self) -> dict[str, Any] | None:
        if self.cancelled or not (0 <= self.cursor < len(self.candidates)):
            return None
        it = self.candidates[self.cursor]
        return {
            "position": f"{self.cursor + 1}/{len(self.candidates)}",
            "question": f"Is this the one? {it.get('title', '')} — {it.get('channel', '')}".strip(" —"),
            "item": it,
            "buttons": ["Yes", "No, next", "Previous", "Cancel"],
        }

    def handle_reply(self, reply: str) -> dict[str, Any]:
        low = (reply or "").strip().lower()
        if low in ("cancel", "stop", "abort"):
            self.cancelled = True
            return {"status": "cancelled", "click": False}

        m_num = re.search(r"\b(?:number|option|#)?\s*(\d+)\b", low)
        if m_num and ("number" in low or "option" in low or low.isdigit()):
            idx = int(m_num.group(1)) - 1
            if 0 <= idx < len(self.candidates):
                self.cursor = idx
                self.confirmed_item = self.candidates[self.cursor]
                return {"status": "confirmed", "click": True, "item": self.confirmed_item}

        if low in ("yes", "y", "yeah", "yep", "confirm", "open it", "click it"):
            it = self.candidates[self.cursor] if 0 <= self.cursor < len(self.candidates) else None
            self.confirmed_item = it
            return {"status": "confirmed", "click": it is not None, "item": it}

        if low in ("no", "n", "next", "no, next", "nope"):
            self.rejected_indices.append(self.cursor)
            self.cursor += 1
            if self.cursor >= len(self.candidates):
                return {
                    "status": "exhausted",
                    "click": False,
                    "message": "That was the last match. Want me to scroll for more or search?",
                    "grounded_actions": ["Scroll down to find more", "Describe it differently"],
                }
            return {"status": "asking", "click": False, **self.current()}

        if low in ("previous", "prev", "back"):
            self.cursor = max(0, self.cursor - 1)
            return {"status": "asking", "click": False, **self.current()}

        return {"status": "asking", "click": False, **(self.current() or {})}
