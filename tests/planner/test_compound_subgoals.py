from __future__ import annotations

import pytest

from llm_planner.subgoals import decompose_goal, verify_subgoal_postcondition


@pytest.mark.parametrize("run_idx", range(5))
def test_compound_youtube_search_5_runs(run_idx: int) -> None:
    sgs = decompose_goal("Open YouTube and search for machine learning")
    assert len(sgs) == 2
    assert sgs[0].kind == "navigate" and "youtube" in (sgs[0].target or "").lower()
    assert sgs[1].kind == "search" and "machine learning" in (sgs[1].query or "").lower()

    ok1, _ = verify_subgoal_postcondition(sgs[0], url="https://www.youtube.com/", title="YouTube")
    ok2, _ = verify_subgoal_postcondition(
        sgs[1],
        url="https://www.youtube.com/results?search_query=machine+learning",
        title="machine learning - YouTube",
    )
    assert ok1 and ok2


@pytest.mark.parametrize("run_idx", range(5))
def test_compound_go_back_and_play_5_runs(run_idx: int) -> None:
    sgs1 = decompose_goal("Click the second video")
    assert len(sgs1) == 1 and sgs1[0].kind == "click"

    sgs2 = decompose_goal("Go back and play the one you opened before")
    assert len(sgs2) == 2
    assert sgs2[0].kind == "go_back"
    assert sgs2[1].kind == "play"

    ok1, _ = verify_subgoal_postcondition(sgs2[0], url="https://www.youtube.com/results?search_query=ml")
    ok2, _ = verify_subgoal_postcondition(sgs2[1], url="https://www.youtube.com/watch?v=abc123", video_playing=True)
    assert ok1 and ok2


@pytest.mark.parametrize("run_idx", range(5))
def test_compound_new_tab_ddg_search_5_runs(run_idx: int) -> None:
    sgs = decompose_goal("Open a new tab, go to DuckDuckGo, and search for Python tutorials")
    assert len(sgs) == 3
    assert sgs[0].kind == "new_tab"
    assert sgs[1].kind == "navigate" and "duckduckgo" in (sgs[1].target or "").lower()
    assert sgs[2].kind == "search" and "python tutorials" in (sgs[2].query or "").lower()

    ok1, _ = verify_subgoal_postcondition(sgs[0], url="https://www.google.com", tab_count=2, prev_tab_count=1)
    ok2, _ = verify_subgoal_postcondition(sgs[1], url="https://duckduckgo.com/", tab_count=2, prev_tab_count=2)
    ok3, _ = verify_subgoal_postcondition(
        sgs[2], url="https://duckduckgo.com/?q=Python+tutorials", title="Python tutorials at DuckDuckGo"
    )
    assert ok1 and ok2 and ok3


def test_postcondition_rejects_unverified_search() -> None:
    sgs = decompose_goal("Open YouTube and search for machine learning")
    ok2, reason = verify_subgoal_postcondition(sgs[1], url="https://www.youtube.com/", title="YouTube")
    assert not ok2
    assert "not verified" in reason.lower()
