from __future__ import annotations

import pytest

from aetherphoenix.scroll_target import score_scroll_candidates
from aetherphoenix.tab_registry import ProtectedHomeTabError, TabRegistry
from browser_commands.commands import help_text, parse_browser_command, resolve_new_tab_url
from voice.ptt import PTTStateMachine


def test_browser_commands_and_new_tab_url() -> None:
    assert parse_browser_command("open a tab")["command"] == "new_tab"
    assert parse_browser_command("go to my bookmarks")["url"] == "chrome://bookmarks"
    assert parse_browser_command("what can you do")["command"] == "help"
    assert parse_browser_command("do a backflip")["command"] == "unsupported"
    assert resolve_new_tab_url("open new tab") != "about:blank"
    assert resolve_new_tab_url("open blank tab") == "about:blank"
    assert "tabs:" in help_text()


def test_ptt_tap_hold_repeat_and_blur() -> None:
    ptt = PTTStateMachine(hold_threshold_ms=300)
    # Tap (<300 ms) -> inserts space, records nothing
    ptt.on_keydown(1000.0)
    r_tap = ptt.on_keyup(1150.0)
    assert r_tap["insert_space"] is True and r_tap["recorded"] is False and not ptt.mic_open

    # Hold (>=300 ms) + auto-repeat spam -> 1 recording, mic closed on keyup
    ptt.on_keydown(2000.0)
    ptt.on_keydown(2100.0, is_repeat=True)
    assert ptt.tick(2350.0) == "LISTENING"
    r_hold = ptt.on_keyup(2600.0)
    assert r_hold["recorded"] is True and ptt.recordings_count == 1 and not ptt.mic_open

    # Blur/Escape -> cancels cleanly, no stuck mic
    ptt.on_keydown(3000.0)
    r_blur = ptt.on_blur_or_escape()
    assert r_blur["cancelled"] is True and not ptt.mic_open


def test_scroll_target_main_feed_over_sidebar() -> None:
    cands = [
        {"id": "guide", "tag": "tp-yt-app-drawer", "role": "navigation", "scrollHeight": 2000, "clientHeight": 700, "viewport_area": 168000},
        {"id": "primary", "tag": "ytd-browse", "role": "main", "scrollHeight": 5000, "clientHeight": 700, "viewport_area": 700000},
    ]
    ranked = score_scroll_candidates(cands)
    assert ranked[0]["id"] == "primary"
    ranked_side = score_scroll_candidates(cands, target_name="scroll the sidebar")
    assert ranked_side[0]["id"] == "guide"


def test_tab_registry_protects_home_tab() -> None:
    reg = TabRegistry(protect_home_tab=True, home_url="http://localhost:5173")
    reg.register("t1", "http://localhost:5173", "AetherPhoenix Home", role="HOME")
    reg.register("t2", "https://duckduckgo.com", "DuckDuckGo", role="AGENT", opened_by="agent")
    with pytest.raises(ProtectedHomeTabError):
        reg.assert_can_mutate("t1")
    reg.assert_can_mutate("t1", explicit_user_confirm=True)
    assert reg.active_agent_tab_id == "t2"
    assert len(reg.list_numbered()) == 2
