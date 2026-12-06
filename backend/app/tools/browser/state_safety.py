"""Phase 5: Safety guards for state-changing actions (verify-before-retry, domain allowlist, sensitive-field pause)."""

from typing import Awaitable, Callable, Iterable, Optional
from urllib.parse import urlparse

from pydantic import BaseModel

from app.memory.sensitive_guard import is_sensitive_memory_item


class StateActionResult(BaseModel):
    success: bool
    attempts: int
    verified_already_applied: bool = False
    needs_user_confirmation: bool = False
    reason: str = ""


def validate_domain_allowlist(url: str, allowed_domains: Iterable[str]) -> None:
    """Blocks navigation/actions outside the task's domain allowlist."""
    allowed = [d.lower().strip() for d in allowed_domains if d and d.strip()]
    if not allowed:
        return
    host = (urlparse(url).hostname or "").lower()
    if not host or not any(host == d or host.endswith(f".{d}") for d in allowed):
        raise PermissionError(f"Domain '{host}' is not in task allowlist {allowed}.")


def should_pause_for_sensitive_field(
    label: str = "",
    field_type: Optional[str] = None,
    field_name: str = "",
) -> bool:
    """Always pauses for user on password, OTP, card, CVV, Aadhaar, PAN, bank, or ID fields."""
    return (
        is_sensitive_memory_item(key=field_name, field_type=field_type, label=label)
        is not None
    )


async def execute_state_changing_with_verify(
    action_fn: Callable[[], Awaitable[bool]],
    verify_fn: Callable[[], Awaitable[str]],
    max_retries: int = 3,
    verify_before_retry: bool = True,
) -> StateActionResult:
    """
    Executes a state-changing action (submit, upload, order).
    After a timeout, when verify_before_retry=True:
      - verify_fn() -> 'confirmed': returns success without retrying (prevents duplicates).
      - verify_fn() -> 'uncertain': asks user instead of retrying.
      - verify_fn() -> 'not_applied': retries up to max_retries.
    """
    attempts = 0
    while True:
        attempts += 1
        try:
            ok = await action_fn()
            if ok:
                return StateActionResult(
                    success=True, attempts=attempts, reason="completed"
                )
            if attempts > max_retries:
                return StateActionResult(
                    success=False, attempts=attempts, reason="max_retries_exhausted"
                )
        except TimeoutError:
            if not verify_before_retry:
                if attempts > max_retries:
                    return StateActionResult(
                        success=False, attempts=attempts, reason="timeout_max_retries"
                    )
                continue

            status = await verify_fn()
            if status == "confirmed":
                return StateActionResult(
                    success=True,
                    attempts=attempts,
                    verified_already_applied=True,
                    reason="verified_postcondition_after_timeout",
                )
            if status == "uncertain":
                return StateActionResult(
                    success=False,
                    attempts=attempts,
                    needs_user_confirmation=True,
                    reason="outcome_unverifiable_ask_user",
                )
            # Only retry if explicitly verified as not_applied
            if attempts > max_retries:
                return StateActionResult(
                    success=False, attempts=attempts, reason="not_applied_max_retries"
                )
