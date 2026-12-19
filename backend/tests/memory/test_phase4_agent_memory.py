"""Phase 4 tests for 4-type local memory, consent enforcement, retrieval scoring, and sensitive-data blocklist."""

import pytest

from app.core.config import settings
from app.memory.agent_memory import AgentMemoryStore, MemoryType


def test_memory_healing_flag_defaults_to_off():
    assert settings.MEMORY_ASSISTED_HEALING_ENABLED is False


def test_sensitive_blocklist_rejects_secrets_and_ids(tmp_path):
    store = AgentMemoryStore(db_path=tmp_path / "mem.db")

    blocked_cases = [
        {
            "key": "user_pass",
            "value": "secret123",
            "field_type": "password",
            "label": "Login",
        },
        {"key": "otp_code", "value": "482910", "label": "Enter OTP"},
        {"key": "card_cvv", "value": "412", "label": "CVV"},
        {"key": "payment", "value": "4111 2222 3333 4444", "label": "Payment info"},
        {"key": "gov_id", "value": "1234 5678 9012", "label": "Aadhaar Number"},
        {"key": "tax_id", "value": "ABCDE1234F", "label": "Tax Field"},
        {"key": "bank_acct", "value": "12345678901234", "label": "Bank Account"},
    ]
    for case in blocked_cases:
        with pytest.raises(ValueError):
            store.save_memory(
                MemoryType.WORKING,
                key=case["key"],
                value=case["value"],
                field_type=case.get("field_type"),
                label=case.get("label", ""),
                user_approved=True,
            )


def test_profile_memory_requires_user_approval(tmp_path):
    store = AgentMemoryStore(db_path=tmp_path / "mem.db")
    with pytest.raises(PermissionError):
        store.save_memory(
            MemoryType.PROFILE, key="full_name", value="Alice", user_approved=False
        )

    saved = store.save_memory(
        MemoryType.PROFILE,
        key="full_name",
        value="Alice",
        domain="127.0.0.1",
        user_approved=True,
    )
    assert saved.user_approved is True


def test_four_types_persistence_retrieval_autofill_edit_delete_forget(tmp_path):
    db_file = tmp_path / "mem.db"
    store = AgentMemoryStore(db_path=db_file)

    store.save_memory(
        MemoryType.WORKING,
        key="current_goal",
        value="Register on fixture site",
        importance=0.8,
    )
    store.save_memory(
        MemoryType.EPISODIC,
        key="wizard_fix",
        value="Dismiss modal before clicking Proceed",
        importance=0.9,
    )
    p = store.save_memory(
        MemoryType.PROFILE,
        key="email",
        value="alice@example.com",
        domain="127.0.0.1",
        importance=0.95,
        user_approved=True,
    )
    store.save_memory(
        MemoryType.PROCEDURAL,
        key="login_flow",
        value="open_url -> type email -> type password -> click Sign In",
        domain="127.0.0.1",
        importance=0.85,
    )

    # Re-open from SQLite to confirm persistence
    reloaded = AgentMemoryStore(db_path=db_file)
    assert len(reloaded.list_memories()) == 4

    hits = reloaded.retrieve(
        "email", memory_type=MemoryType.PROFILE, domain="127.0.0.1"
    )
    assert len(hits) == 1
    assert hits[0].record.value == "alice@example.com"
    assert hits[0].combined_score > 0.0

    # Autofill suggestion requires confirmation and blocks sensitive fields
    sug = reloaded.suggest_autofill("Email", domain="127.0.0.1")
    assert (
        sug is not None
        and sug["requires_user_confirmation"] is True
        and sug["suggested_value"] == "alice@example.com"
    )
    assert reloaded.suggest_autofill("Password", domain="127.0.0.1") is None

    # Edit, delete, forget
    updated = reloaded.update_memory(p.memory_id, "alice.new@example.com")
    assert updated.value == "alice.new@example.com"
    assert reloaded.delete_memory(p.memory_id) is True
    assert reloaded.forget_all() == 3
    assert reloaded.list_memories() == []
