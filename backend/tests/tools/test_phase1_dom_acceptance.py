"""Phase 1 acceptance & unit tests for DOM-first typed browser automation."""

from uuid import uuid4

import pytest
from playwright.async_api import async_playwright
from shared.contracts.browser_actions import (
    BrowserActionRequest,
    BrowserActionType,
    LocatorSpec,
    PostconditionSpec,
    PostconditionType,
    get_action_risk_level,
)
from shared.contracts.permission import RiskLevel
from shared.contracts.task import Task, TaskCategory

from app.core.config import settings
from app.tools.browser.dom import DOMAutomation
from app.tools.browser.interface import BrowserAdapter
from tests.fixtures.site.server import start_fixture_server


def test_feature_flag_defaults_to_off():
    assert settings.DOM_BROWSER_ENABLED is False


def test_action_risk_level_mapping():
    assert (
        get_action_risk_level(BrowserActionRequest(action=BrowserActionType.SCREENSHOT))
        == RiskLevel.LOW
    )
    assert (
        get_action_risk_level(
            BrowserActionRequest(action=BrowserActionType.EXTRACT_TEXT)
        )
        == RiskLevel.LOW
    )
    assert (
        get_action_risk_level(
            BrowserActionRequest(action=BrowserActionType.TYPE, value="hi")
        )
        == RiskLevel.MEDIUM
    )
    assert (
        get_action_risk_level(BrowserActionRequest(action=BrowserActionType.CLICK))
        == RiskLevel.MEDIUM
    )
    assert (
        get_action_risk_level(
            BrowserActionRequest(action=BrowserActionType.CLICK, is_submit=True)
        )
        == RiskLevel.HIGH
    )
    assert (
        get_action_risk_level(
            BrowserActionRequest(
                action=BrowserActionType.UPLOAD_FILE, file_path="a.txt"
            )
        )
        == RiskLevel.HIGH
    )
    assert (
        get_action_risk_level(
            BrowserActionRequest(action=BrowserActionType.CLICK, is_critical=True)
        )
        == RiskLevel.CRITICAL
    )


@pytest.mark.asyncio
async def test_adapter_blocks_when_feature_flag_off():
    adapter = BrowserAdapter()
    task = Task(
        workflow_id=uuid4(),
        task_name="Blocked typed action",
        description="Test flag off",
        category=TaskCategory.BROWSER,
        required_tool="browser_automation",
        expected_output="Blocked when flag is off",
        inputs={"action": "open_url", "url": "http://127.0.0.1:1/"},
    )
    res = await adapter.execute(task)
    assert res.success is False
    assert "disabled" in res.error.error_message.lower()


@pytest.mark.asyncio
async def test_phase1_fixture_site_20_runs_each(tmp_path):
    server, base_url = start_fixture_server()
    upload_sample = tmp_path / "sample_doc.txt"
    upload_sample.write_text("phase1 upload payload", encoding="utf-8")

    results = {
        "login": 0,
        "signup_validation": 0,
        "wizard": 0,
        "upload": 0,
        "overlays_delayed": 0,
        "iframe": 0,
        "slow_endpoint": 0,
        "tabs_keys_observe": 0,
    }

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            for run_idx in range(20):
                context = await browser.new_context()
                page = await context.new_page()
                dom = DOMAutomation(page)

                # 1. Login form (fake credentials)
                try:
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.OPEN_URL,
                            url=f"{base_url}/login.html",
                            postcondition=PostconditionSpec(
                                type=PostconditionType.URL_CONTAINS,
                                expected="login.html",
                            ),
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.TYPE,
                            locator=LocatorSpec(label="Email"),
                            value="demo@example.com",
                            postcondition=PostconditionSpec(
                                type=PostconditionType.VALUE_EQUALS,
                                target=LocatorSpec(label="Email"),
                                expected="demo@example.com",
                            ),
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.TYPE,
                            locator=LocatorSpec(placeholder="Enter password"),
                            value="demo1234",
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.CLICK,
                            locator=LocatorSpec(role="button", name="Sign In"),
                            is_submit=True,
                            postcondition=PostconditionSpec(
                                type=PostconditionType.TEXT_VISIBLE,
                                expected="Welcome, Demo User",
                            ),
                        )
                    )
                    results["login"] += 1
                except Exception:
                    pass

                # 2. Signup form with validation error + dropdown + checkbox + radio
                try:
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.OPEN_URL,
                            url=f"{base_url}/signup.html",
                        )
                    )
                    # Trigger validation error first
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.CLICK,
                            locator=LocatorSpec(role="button", name="Register"),
                            is_submit=True,
                            postcondition=PostconditionSpec(
                                type=PostconditionType.TEXT_VISIBLE,
                                expected="Full name is required",
                            ),
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.TYPE,
                            locator=LocatorSpec(label="Full Name"),
                            value="Alice Tester",
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.SELECT,
                            locator=LocatorSpec(label="Role"),
                            value="researcher",
                            postcondition=PostconditionSpec(
                                type=PostconditionType.VALUE_EQUALS,
                                target=LocatorSpec(label="Role"),
                                expected="researcher",
                            ),
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.CHECK,
                            locator=LocatorSpec(label="Pro"),
                            checked=True,
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.CHECK,
                            locator=LocatorSpec(label="Accept Terms"),
                            checked=True,
                            postcondition=PostconditionSpec(
                                type=PostconditionType.CHECKED_EQUALS,
                                target=LocatorSpec(label="Accept Terms"),
                                expected=True,
                            ),
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.CLICK,
                            locator=LocatorSpec(role="button", name="Register"),
                            is_submit=True,
                            postcondition=PostconditionSpec(
                                type=PostconditionType.TEXT_VISIBLE,
                                expected="Account created for Alice Tester (researcher)",
                            ),
                        )
                    )
                    results["signup_validation"] += 1
                except Exception:
                    pass

                # 3. Multi-step wizard
                try:
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.OPEN_URL,
                            url=f"{base_url}/wizard.html",
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.TYPE,
                            locator=LocatorSpec(label="Organization"),
                            value="PhoenixLab",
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
                            action=BrowserActionType.SELECT,
                            locator=LocatorSpec(label="Environment"),
                            value="staging",
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.CLICK,
                            locator=LocatorSpec(role="button", name="Finish"),
                            is_submit=True,
                            postcondition=PostconditionSpec(
                                type=PostconditionType.TEXT_VISIBLE,
                                expected="Wizard Complete: PhoenixLab / staging",
                            ),
                        )
                    )
                    results["wizard"] += 1
                except Exception:
                    pass

                # 4. File upload
                try:
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.OPEN_URL,
                            url=f"{base_url}/upload.html",
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.UPLOAD_FILE,
                            locator=LocatorSpec(label="Select File"),
                            file_path=str(upload_sample),
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.CLICK,
                            locator=LocatorSpec(role="button", name="Upload Now"),
                            is_submit=True,
                            postcondition=PostconditionSpec(
                                type=PostconditionType.TEXT_VISIBLE,
                                expected="Uploaded: sample_doc.txt",
                            ),
                        )
                    )
                    results["upload"] += 1
                except Exception:
                    pass

                # 5. Cookie banner + modal overlay + delayed content
                try:
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.OPEN_URL,
                            url=f"{base_url}/overlays.html",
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
                                type=PostconditionType.TEXT_VISIBLE,
                                expected="Action Confirmed",
                            ),
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.WAIT_FOR,
                            locator=LocatorSpec(text="Delayed Content Ready"),
                        )
                    )
                    results["overlays_delayed"] += 1
                except Exception:
                    pass

                # 6. Iframe interaction
                try:
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.OPEN_URL,
                            url=f"{base_url}/iframe_host.html",
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.HANDLE_FRAME,
                            frame_selector="#inner-frame",
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.TYPE,
                            locator=LocatorSpec(label="Frame Note"),
                            value="HelloFrame",
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.CLICK,
                            locator=LocatorSpec(role="button", name="Save Frame"),
                            postcondition=PostconditionSpec(
                                type=PostconditionType.TEXT_VISIBLE,
                                expected="Frame Saved: HelloFrame",
                            ),
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.HANDLE_FRAME,
                            frame_selector=None,
                        )
                    )
                    results["iframe"] += 1
                except Exception:
                    pass

                # 7. Slow endpoint
                try:
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.OPEN_URL,
                            url=f"{base_url}/slow",
                            postcondition=PostconditionSpec(
                                type=PostconditionType.TEXT_VISIBLE,
                                expected="Slow Response OK",
                            ),
                        )
                    )
                    results["slow_endpoint"] += 1
                except Exception:
                    pass

                # 8. Tab switch + press_key + extract_text + observe
                try:
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.OPEN_URL,
                            url=f"{base_url}/iframe_host.html",
                        )
                    )
                    async with context.expect_page():
                        await dom.execute_typed_action(
                            BrowserActionRequest(
                                action=BrowserActionType.CLICK,
                                locator=LocatorSpec(role="link", name="Open Login Tab"),
                            )
                        )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.SWITCH_TAB,
                            tab_index=1,
                            postcondition=PostconditionSpec(
                                type=PostconditionType.URL_CONTAINS,
                                expected="login.html",
                            ),
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.TYPE,
                            locator=LocatorSpec(label="Email"),
                            value="tab@example.com",
                        )
                    )
                    await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.PRESS_KEY,
                            locator=LocatorSpec(label="Email"),
                            key="Tab",
                        )
                    )
                    ext = await dom.execute_typed_action(
                        BrowserActionRequest(
                            action=BrowserActionType.EXTRACT_TEXT,
                            locator=LocatorSpec(role="heading", name="Login"),
                        ),
                        capture_observation=True,
                    )
                    assert ext.extracted_text == "Login"
                    assert (
                        ext.observation is not None and ext.observation.screenshot_b64
                    )
                    results["tabs_keys_observe"] += 1
                except Exception:
                    pass

                await context.close()
            await browser.close()
    finally:
        server.shutdown()

    print("\n=== PHASE 1 ACCEPTANCE RESULTS (20 runs each) ===")
    for k, v in results.items():
        print(f"  {k}: {v}/20 ({v/20*100:.1f}%)")
        assert v == 20, f"Task {k} scored {v}/20"
