from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from playwright.async_api import async_playwright

from aetherphoenix.confirm_loop import ConfirmLoop
from aetherphoenix.item_grouper import filter_countable_items, group_page_items


@pytest.mark.parametrize("run_idx", range(5))
def test_youtube_home_grouping_skips_ad_and_confirms_before_click(run_idx: int) -> None:
    fixture = Path("tests/fixtures/youtube_home_like.html").resolve()

    async def _run() -> list[dict]:
        async with async_playwright() as p:
            b = await p.chromium.launch(headless=True)
            page = await b.new_page()
            await page.goto(fixture.as_uri())
            items = await group_page_items(page)
            await b.close()
            return items

    items = asyncio.run(_run())
    countable, notes = filter_countable_items(items)
    assert any("sponsored" in n.lower() for n in notes)
    assert len(countable) == 3  # 3 non-ad videos (short excluded by default)

    # "click the second video" -> candidate #1 is the 2nd NON-ad video ("OpenAI GPT-5 Deep Dive")
    loop = ConfirmLoop([countable[1], countable[2]], mode="always")
    assert not loop.should_auto_click(clear_winner=True)
    cur = loop.current()
    assert cur is not None and "OpenAI GPT-5 Deep Dive" in cur["question"]

    # "no" -> moves to 3rd video, 0 clicks so far
    r1 = loop.handle_reply("no")
    assert r1["click"] is False
    assert "Python Full Course" in r1["question"]

    # "yes" -> confirms 3rd video
    r2 = loop.handle_reply("yes")
    assert r2["click"] is True
    assert r2["item"]["href"] == "/watch?v=vid3"


def test_confirm_loop_cancel_and_exhausted_grounded_fallback() -> None:
    items = [{"ref": "card_1", "title": "Video A", "channel": "Ch A", "href": "/watch?v=1"}]
    loop_cancel = ConfirmLoop(items, mode="always")
    assert loop_cancel.handle_reply("cancel")["click"] is False

    loop_end = ConfirmLoop(items, mode="always")
    res = loop_end.handle_reply("no")
    assert res["status"] == "exhausted"
    assert "scroll" in res["message"].lower()
    assert not any("top 10" in a.lower() for a in res["grounded_actions"])
