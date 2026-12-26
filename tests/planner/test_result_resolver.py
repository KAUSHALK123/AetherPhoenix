from __future__ import annotations

from aetherphoenix.result_resolver import resolve_result_item


ITEMS = [
    {"index": 1, "ref": "e1", "title": "Intro to Neural Networks", "channel": "3Blue1Brown", "in_viewport": True},
    {"index": 2, "ref": "e2", "title": "OpenAI GPT-5 & Agents Deep Dive", "channel": "AI Explained", "in_viewport": True},
    {"index": 3, "ref": "e3", "title": "Python Full Course for Beginners", "channel": "freeCodeCamp", "in_viewport": True},
    {"index": 4, "ref": "e4", "title": "Transformers Explained Visually", "channel": "StatQuest", "in_viewport": True},
]


def test_click_openai_video() -> None:
    res = resolve_result_item("click on the OpenAI video", ITEMS)
    assert res["status"] == "matched"
    assert res["item"]["ref"] == "e2"


def test_open_video_by_channel() -> None:
    res = resolve_result_item("open the video by freeCodeCamp", ITEMS)
    assert res["status"] == "matched"
    assert res["item"]["ref"] == "e3"


def test_click_one_about_transformers() -> None:
    res = resolve_result_item("click the one about transformers", ITEMS)
    assert res["status"] == "matched"
    assert res["item"]["ref"] == "e4"


def test_ambiguous_that_one_asks() -> None:
    res = resolve_result_item("that one", ITEMS)
    assert res["status"] == "ambiguous"
    assert len(res["candidates"]) >= 2


def test_not_found_returns_clear_message() -> None:
    res = resolve_result_item("click on the quantum unicorn video", ITEMS)
    assert res["status"] == "not_found"
    assert "can't find" in res["message"].lower()
