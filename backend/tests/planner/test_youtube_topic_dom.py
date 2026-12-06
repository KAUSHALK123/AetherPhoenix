"""Tests for YouTube/utube 'open topic ...' decomposition and DOM-first playback."""

from uuid import uuid4

import pytest
from playwright.async_api import async_playwright
from shared.contracts.browser_actions import (
    BrowserActionRequest,
    BrowserActionType,
    LocatorSpec,
    PostconditionSpec,
    PostconditionType,
)

from app.planner.decomposer import TaskDecompositionEngine
from app.tools.browser.dom import DOMAutomation
from tests.fixtures.site.server import start_fixture_server


def test_decomposer_handles_open_topic_in_utube():
    decomposer = TaskDecompositionEngine()
    for prompt in [
        "can u open topic machine leanring in utube",
        "open youtube (Follow-up instruction: can u open topic machine leanring in utube)",
    ]:
        tasks = decomposer._decompose_browser_goal(prompt, uuid4())
        nav = [t for t in tasks if t.inputs.get("action") == "navigate"][0]
        assert "search_query=machine+leanring" in nav.inputs["url"]
        play_tasks = [t for t in tasks if t.inputs.get("action") == "interact"]
        assert len(play_tasks) == 1
        assert play_tasks[0].inputs["interaction_action"] == "click"


@pytest.mark.asyncio
async def test_dom_youtube_topic_search_and_open_on_fixture():
    server, base_url = start_fixture_server()
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            dom = DOMAutomation(page)

            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.OPEN_URL,
                    url=f"{base_url}/youtube_mock.html",
                )
            )
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.TYPE,
                    locator=LocatorSpec(placeholder="Search"),
                    value="machine learning",
                )
            )
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.CLICK,
                    locator=LocatorSpec(role="button", name="Search"),
                    postcondition=PostconditionSpec(
                        type=PostconditionType.TEXT_VISIBLE,
                        expected="Intro to machine learning",
                    ),
                )
            )
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.CLICK,
                    locator=LocatorSpec(role="link", name="Intro to machine learning"),
                    postcondition=PostconditionSpec(
                        type=PostconditionType.TEXT_VISIBLE,
                        expected="Playing: Intro to machine learning",
                    ),
                )
            )
            await browser.close()
    finally:
        server.shutdown()
