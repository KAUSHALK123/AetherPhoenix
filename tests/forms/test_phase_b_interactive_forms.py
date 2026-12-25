"""Tests for Phase B interactive form flow (Mode 1, Mode 2, handlers, skip, change, submit gate)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from browser_engine.adapter import BrowserAdapter
from forms.discovery import clean_label_text, discover_forms
from forms.interactive import normalize_field_value, run_guided_form_session

FORM_HTML = Path(__file__).resolve().parents[1] / "fixtures" / "form.html"


@pytest.mark.asyncio
async def test_phase_b_discovery_skips_disabled_and_honeypot() -> None:
    adapter = BrowserAdapter(headless=True)
    try:
        await adapter.open(f"file:///{FORM_HTML.resolve().as_posix()}")
        disc = await discover_forms(adapter)
        labels = [clean_label_text(f.label) for f in disc.fields]
        assert "First name" in labels
        assert "Account ID (Disabled)" not in labels
        assert all("hp_trap" not in (f.name or "") for f in disc.fields)
        assert len(disc.fields) == 9
    finally:
        await adapter.close()


def test_date_two_formats_and_tel_normalization() -> None:
    assert normalize_field_value("date", "25/12/2026") == "2026-12-25"
    assert normalize_field_value("date", "2026-12-25") == "2026-12-25"
    assert normalize_field_value("tel", "+91 999-999-9999") == "+919999999999"


@pytest.mark.asyncio
async def test_phase_b_mode1_guided_skip_change_and_submit_gate() -> None:
    adapter = BrowserAdapter(headless=True)
    try:
        await adapter.open(f"file:///{FORM_HTML.resolve().as_posix()}")
        answers = iter(
            [
                "Kk",               # First name
                "wrong@test.com",   # Email
                "25",               # Age
                "change email",     # Jump back to Email
                "kk@test.com",      # Corrected Email
                "9999999999",       # Phone (re-asks remaining after Email? No, resumes from Email -> Age -> Phone)
                "9999999999",       # Phone
                "25/12/2026",       # Date of birth
                "Karnataka",        # State (select)
                "male",             # Gender (radio)
                "yes",              # I agree (checkbox)
                "skip",             # Notes (optional)
            ]
        )
        submit_asked = False

        async def _ask(lbl: str, _f) -> str:
            return next(answers, "skip")

        async def _sub(_filled: dict[str, str]) -> bool:
            nonlocal submit_asked
            submit_asked = True
            return False

        res = await run_guided_form_session(
            adapter,
            prompt_text="fill the form",
            ask_user_fn=_ask,
            confirm_submit_fn=_sub,
            force_mode1=True,
        )
        assert res["mode"] == "mode_1"
        assert res["llm_calls"] == 0
        assert submit_asked is True
        assert res["submitted"] is False
        assert len(res["filled"]) >= 7
    finally:
        await adapter.close()


@pytest.mark.asyncio
async def test_phase_b_mode2_known_details_preview_then_mode1_missing() -> None:
    adapter = BrowserAdapter(headless=True)
    try:
        await adapter.open(f"file:///{FORM_HTML.resolve().as_posix()}")
        preview_seen = False

        async def _prev(m: dict[str, str]) -> bool:
            nonlocal preview_seen
            preview_seen = len(m) >= 1
            return True

        async def _ask(lbl: str, _f) -> str:
            return "skip"

        res = await run_guided_form_session(
            adapter,
            prompt_text="fill with my name as Kk, email as kk@test.com, phone as 9999999999",
            ask_user_fn=_ask,
            confirm_preview_fn=_prev,
            confirm_submit_fn=lambda _f: False,
        )
        assert res["mode"] == "mode_2"
        assert preview_seen is True
        assert res["submitted"] is False
    finally:
        await adapter.close()
