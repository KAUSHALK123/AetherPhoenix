from __future__ import annotations

import pytest

from forms.submit_gate import SubmitGate, SubmitGateError


def test_submit_blocked_from_planner_step_edit_and_healing() -> None:
    gate = SubmitGate()
    for source in ("planner_output", "step_mode_edit", "healing_retry"):
        assert gate.is_risky_submit("click", "Submit Form")
        with pytest.raises(SubmitGateError, match="BLOCKED"):
            gate.verify_and_consume(None, f"{source}:submit")


def test_completeness_check_refuses_missing_required() -> None:
    gate = SubmitGate()
    questions = [
        {"title": "Name", "kind": "text", "required": True, "hidden": False, "disabled": False},
        {"title": "Gender", "kind": "single-choice", "required": True, "hidden": False, "disabled": False},
    ]
    ok, missing = gate.check_completeness(questions, filled_titles={"Name"})
    assert not ok
    assert any("Gender" in m for m in missing)


def test_one_time_token_allows_once_then_blocks() -> None:
    gate = SubmitGate()
    tok = gate.issue_token("submit_form")
    gate.verify_and_consume(tok, "submit_form")
    with pytest.raises(SubmitGateError):
        gate.verify_and_consume(tok, "submit_form")
