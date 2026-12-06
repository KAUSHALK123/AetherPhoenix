"""Phase 6: 5 scripted demos on the local fixture site."""

import asyncio
import json
import urllib.request

import pytest
from playwright.async_api import async_playwright
from shared.contracts.browser_actions import (
    BrowserActionRequest,
    BrowserActionType,
    LocatorSpec,
    PostconditionSpec,
    PostconditionType,
)

from app.memory.agent_memory import AgentMemoryStore, MemoryType
from app.tools.browser.dom import DOMAutomation
from app.tools.browser.live_session import LiveAgentSession
from app.tools.browser.state_safety import execute_state_changing_with_verify
from tests.fixtures.site.server import start_fixture_server


@pytest.mark.asyncio
async def test_phase6_five_scripted_demos(tmp_path):
    server, base_url = start_fixture_server()
    store = AgentMemoryStore(db_path=tmp_path / "demo_mem.db")
    store.save_memory(
        MemoryType.PROFILE,
        key="Full Name",
        value="Demo User",
        domain="127.0.0.1",
        importance=0.9,
        user_approved=True,
    )
    sess = LiveAgentSession(run_id="phase6-demo", logs_dir=tmp_path / "runs")
    sess.set_speed(0)

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            dom = DOMAutomation(page)

            # Demo 1: Autofilled registration with user-approved profile memory
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.OPEN_URL, url=f"{base_url}/signup.html"
                )
            )
            sug = store.suggest_autofill("Full Name", domain="127.0.0.1")
            assert sug is not None and sug["requires_user_confirmation"] is True
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.TYPE,
                    locator=LocatorSpec(label="Full Name"),
                    value=sug["suggested_value"],
                )
            )
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.CHECK,
                    locator=LocatorSpec(label="Accept Terms"),
                    checked=True,
                )
            )
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.CLICK,
                    locator=LocatorSpec(role="button", name="Register"),
                    is_submit=True,
                    postcondition=PostconditionSpec(
                        type=PostconditionType.TEXT_VISIBLE,
                        expected="Account created for Demo User (developer)",
                    ),
                )
            )
            sess.record_step(
                1,
                5,
                "type",
                "Full Name",
                reason="Demo 1: Autofilled from approved profile memory",
                value=sug["suggested_value"],
            )

            # Demo 2: Multi-step wizard + validation error recovery
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.OPEN_URL, url=f"{base_url}/wizard.html"
                )
            )
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.TYPE,
                    locator=LocatorSpec(label="Organization"),
                    value="DemoOrg",
                )
            )
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.CLICK,
                    locator=LocatorSpec(role="button", name="Next Step"),
                )
            )
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.CLICK,
                    locator=LocatorSpec(role="button", name="Finish"),
                    postcondition=PostconditionSpec(
                        type=PostconditionType.TEXT_VISIBLE,
                        expected="Wizard Complete: DemoOrg / local",
                    ),
                )
            )
            sess.record_step(
                2, 5, "click", "Finish", reason="Demo 2: Multi-step wizard completed"
            )

            # Demo 3: Overlay safely dismissed
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.OPEN_URL, url=f"{base_url}/overlays.html"
                )
            )
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.CLICK,
                    locator=LocatorSpec(role="button", name="Close Notice"),
                )
            )
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.CLICK,
                    locator=LocatorSpec(role="button", name="Accept Cookies"),
                )
            )
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.CLICK,
                    locator=LocatorSpec(role="button", name="Proceed"),
                    postcondition=PostconditionSpec(
                        type=PostconditionType.TEXT_VISIBLE, expected="Action Confirmed"
                    ),
                )
            )
            sess.record_step(
                3,
                5,
                "click",
                "Proceed",
                reason="Demo 3: Overlays dismissed before proceed",
            )

            # Demo 4: CAPTCHA handed to user (Takeover mode, never bypassed)
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.OPEN_URL, url=f"{base_url}/captcha.html"
                )
            )
            sess.enter_takeover("CAPTCHA challenge detected; awaiting user")
            assert sess.state == "takeover"
            # Simulate user solving CAPTCHA and handing control back
            await dom.execute_typed_action(
                BrowserActionRequest(
                    action=BrowserActionType.CLICK,
                    locator=LocatorSpec(role="button", name="I am human"),
                    postcondition=PostconditionSpec(
                        type=PostconditionType.TEXT_VISIBLE, expected="Verified by User"
                    ),
                )
            )
            sess.hand_back()
            assert sess.state == "running"
            sess.record_step(
                4,
                5,
                "takeover",
                "CAPTCHA",
                reason="Demo 4: Handed CAPTCHA to user and resumed",
            )

            # Demo 5: Order-timeout comparison (verify-before-retry prevents duplicate)
            def post_order():
                req = urllib.request.Request(
                    f"{base_url}/api/place_order?timeout=1",
                    data=json.dumps({"item": "demo-item"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(req, timeout=0.10) as r:
                        return r.status == 200
                except Exception as e:
                    raise TimeoutError(str(e))

            def get_count():
                with urllib.request.urlopen(f"{base_url}/api/orders", timeout=2.0) as r:
                    return json.loads(r.read().decode("utf-8"))["count"]

            res = await execute_state_changing_with_verify(
                action_fn=lambda: asyncio.to_thread(post_order),
                verify_fn=lambda: asyncio.to_thread(
                    lambda: "confirmed" if get_count() >= 1 else "not_applied"
                ),
                max_retries=3,
                verify_before_retry=True,
            )
            assert (
                res.success is True
                and res.verified_already_applied is True
                and get_count() == 1
            )
            sess.record_step(
                5,
                5,
                "verify_order",
                "place_order",
                reason="Demo 5: Verified postcondition after timeout; 0 duplicates",
            )
            log_file = sess.save_replay_log()
            assert log_file.exists()

            await browser.close()
    finally:
        server.shutdown()
