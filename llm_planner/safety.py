import re
from typing import Any, Callable

from shared.contracts.task import Task

from llm_planner.tool_catalog import SafetyDecision

_IRREVERSIBLE_RE = re.compile(
    r"\b(?:submit|pay|payment|checkout|purchase|buy|delete|remove|drop|erase|send|email|transfer|publish)\b",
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
