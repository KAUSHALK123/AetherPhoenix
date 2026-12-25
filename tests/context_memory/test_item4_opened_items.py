"""Unit tests for Item 4: opened_items interaction history."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aetherphoenix.context_manager import ContextManager


def test_opened_items_before_vs_last_opened() -> None:
    cm = ContextManager()
    cm.record_opened_item(title="Video 2", url="https://youtube.com/watch?v=vid2", ref="e2", tab_id=0)
    cm.record_opened_item(title="Video 4", url="https://youtube.com/watch?v=vid4", ref="e4", tab_id=0)

    r_before = cm.resolve_references("go back and play the one you opened before")
    assert r_before["opened_match"]["url"] == "https://youtube.com/watch?v=vid2"

    r_last = cm.resolve_references("play the last one I opened")
    assert r_last["opened_match"]["url"] == "https://youtube.com/watch?v=vid4"
