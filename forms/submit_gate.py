from __future__ import annotations

import re
import secrets
from typing import Any


_RISKY_SUBMIT_RE = re.compile(
    r"\b(?:submit|send|place\s+order|buy\s+now|pay|checkout|delete|confirm\s+order)\b",
    re.I,
)


class SubmitGateError(PermissionError):
    """Raised when an executor attempts a submit/risky action without a valid one-time approval token."""


class SubmitGate:
    """Hard code-level submit gate: blocks submit/pay/delete unless a one-time token is issued."""

    def __init__(self) -> None:
        self._tokens: dict[str, str] = {}

    @staticmethod
    def is_risky_submit(action: str, target_label: str = "") -> bool:
        act = (action or "").lower()
        if act in ("submit", "form_submit"):
            return True
        if act in ("click", "press", "enter") and _RISKY_SUBMIT_RE.search(target_label or ""):
            return True
        return False

    @staticmethod
    def check_completeness(
        questions: list[dict[str, Any]],
        filled_titles: set[str],
        validation_errors: list[str] | None = None,
    ) -> tuple[bool, list[str]]:
        missing: list[str] = []
        for q in questions:
            if q.get("hidden") or q.get("disabled") or q.get("kind") == "button/action":
                continue
            if q.get("required") and q.get("title") not in filled_titles:
                missing.append(f"Missing required: {q.get('title')}")
        for err in validation_errors or []:
            missing.append(f"Validation error: {err}")
        return (len(missing) == 0), missing

    def issue_token(self, action_signature: str) -> str:
        tok = secrets.token_urlsafe(16)
        self._tokens[tok] = action_signature
        return tok

    def verify_and_consume(self, token: str | None, action_signature: str) -> None:
        if not token or token not in self._tokens:
            raise SubmitGateError(
                f"BLOCKED: '{action_signature}' requires explicit one-time user approval token."
            )
        expected = self._tokens.pop(token)
        if expected != action_signature:
            raise SubmitGateError(
                f"BLOCKED: approval token mismatch (expected '{expected}', got '{action_signature}')."
            )
