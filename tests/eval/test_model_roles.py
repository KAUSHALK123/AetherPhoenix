from __future__ import annotations

from aetherphoenix.model_roles import get_role_models, probe_roles, should_escalate_replan


def test_role_models_configured_and_no_secrets() -> None:
    roles = get_role_models()
    assert set(roles.keys()) == {"planner", "vision", "fast", "stt", "replan"}
    for v in roles.values():
        assert v and "gsk_" not in v


def test_replan_escalation_after_two_retries() -> None:
    assert not should_escalate_replan(0)
    assert not should_escalate_replan(1)
    assert should_escalate_replan(2)


def test_probe_roles_offline() -> None:
    rows = probe_roles(run_live=False)
    assert len(rows) == 5
    assert all(r["status"] == "OK" for r in rows)
