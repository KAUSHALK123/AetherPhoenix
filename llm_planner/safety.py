import re
from typing import Any, Callable

from shared.contracts.task import Task

from llm_planner.audit import is_url_in_allowlist
from llm_planner.tool_catalog import SafetyDecision

_IRREVERSIBLE_RE = re.compile(
    r"\b(?:submit|pay|payment|checkout|purchase|buy|delete|remove|drop|erase|send|email|transfer|publish|password|passcode|otp)\b",
    re.I,
)


def evaluate_task_safety(task: Task) -> SafetyDecision:
    """
    Determines whether executing `task` performs an irreversible or HIGH/CRITICAL risk
    action (submit, pay, delete, send) requiring explicit user confirmation.
    """
    inputs = getattr(task, "inputs", {}) or {}
    text_parts = [
        task.task_name or "",
        task.description or "",
        str(inputs.get("action") or ""),
        str(inputs.get("target") or ""),
        str(inputs.get("command") or ""),
    ]
    joined = " ".join(text_parts)
    risk = str(getattr(task, "risk_level", "LOW") or "LOW").upper()

    m = _IRREVERSIBLE_RE.search(joined)
    if m:
        # Bug 2: do not falsely gate harmless search actions (e.g. "Submit search" on a search bar)
        tok = m.group(0).lower()
        is_benign_search = (
            tok == "submit"
            and "search" in joined.lower()
            and not re.search(r"\b(?:form|order|account|application|checkout|payment|delete|send|password|otp)\b", joined, re.I)
            and risk not in ("HIGH", "CRITICAL")
        )
        if not is_benign_search:
            return SafetyDecision(
                requires_confirmation=True,
                reason=f"Irreversible action detected ('{m.group(0)}') in step '{task.task_name}'",
                risk_level="HIGH" if risk in ("LOW", "MEDIUM") else risk,
            )
    if risk in ("HIGH", "CRITICAL"):
        return SafetyDecision(
            requires_confirmation=True,
            reason=f"Tool '{task.required_tool}' carries {risk} risk for step '{task.task_name}'",
            risk_level=risk,
        )
    return SafetyDecision(requires_confirmation=False, reason="", risk_level=risk)


def require_user_confirmation(
    task: Task,
    confirm_fn: Callable[[Task, SafetyDecision], bool] | None = None,
) -> tuple[bool, SafetyDecision]:
    """
    Evaluates safety for `task`. Returns `(allowed, decision)`.
    When confirmation is required and no `confirm_fn` approves, blocks execution (`False`).
    """
    decision = evaluate_task_safety(task)
    if not decision.requires_confirmation:
        return True, decision
    if confirm_fn is None:
        return False, decision
    return bool(confirm_fn(task, decision)), decision


def check_pre_action_policy(
    task: Task,
    current_url: str = "",
    allowed_domains: list[str] | None = None,
) -> tuple[bool, str]:
    """
    Real-time pre-action URL & domain allowlist check executed immediately before each action (G-2).
    Validates both any target navigation URL and the active browser page URL.
    """
    inputs = getattr(task, "inputs", {}) or {}
    target_url = str(inputs.get("url") or "").strip()
    if target_url:
        ok, reason = is_url_in_allowlist(target_url, allowed_domains)
        if not ok:
            return False, reason
    if current_url:
        ok, reason = is_url_in_allowlist(current_url, allowed_domains)
        if not ok:
            return False, reason
    return True, ""
