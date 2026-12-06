"""Phase 2 acceptance & unit tests for vision fallback, DPI mapping, redaction, and STOP/dry-run."""

import io
from uuid import uuid4

import pytest
from PIL import Image
from playwright.async_api import async_playwright
from shared.contracts.browser_actions import (
    BrowserActionRequest,
    BrowserActionType,
    LocatorSpec,
    PostconditionSpec,
    PostconditionType,
)
from shared.contracts.task import Task, TaskCategory

from app.core.config import settings
from app.tools.browser.interface import BrowserAdapter
from app.tools.browser.vision_control import (
    BoundingBox,
    DesktopWindowGuard,
    VisionFallbackExecutor,
    VisionProposal,
    map_screenshot_to_viewport,
    map_viewport_to_screenshot,
    redact_screenshot,
)
from tests.fixtures.site.server import start_fixture_server


def test_vision_flag_defaults_to_off():
    assert settings.VISION_CONTROL_ENABLED is False


def test_dpi_coordinate_mapping_and_clamping():
    vx, vy = map_screenshot_to_viewport(
        200.0, 400.0, dpr=2.0, viewport_width=1280, viewport_height=720
    )
    assert (vx, vy) == (100.0, 200.0)
    px, py = map_viewport_to_screenshot(100.0, 200.0, dpr=2.0)
    assert (px, py) == (200.0, 400.0)
    cx, cy = map_screenshot_to_viewport(
        5000.0, -20.0, dpr=1.0, viewport_width=800, viewport_height=600
    )
    assert (cx, cy) == (799.0, 0.0)


def test_screenshot_redaction_blacks_out_sensitive_box():
    img = Image.new("RGB", (200, 100), color=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    boxes = [BoundingBox(x=10, y=10, width=40, height=20, reason="password")]
    redacted = redact_screenshot(buf.getvalue(), boxes, dpr=2.0)
    out = Image.open(io.BytesIO(redacted))
    assert out.getpixel((30, 30)) == (0, 0, 0)
    assert out.getpixel((5, 5)) == (255, 255, 255)


@pytest.mark.asyncio
async def test_desktop_guard_requires_permission_and_bounds():
    guard_none = DesktopWindowGuard(permission_manager=None)
    with pytest.raises(PermissionError):
        await guard_none.verify_and_clamp(50, 50, (0, 0, 800, 600))

    class DenyPM:
        def check_permission(self, **kwargs):
            return False

    guard_deny = DesktopWindowGuard(permission_manager=DenyPM())
    with pytest.raises(PermissionError):
        await guard_deny.verify_and_clamp(50, 50, (0, 0, 800, 600))

    class AllowPM:
        def check_permission(self, **kwargs):
            return True

    guard_ok = DesktopWindowGuard(permission_manager=AllowPM())
    assert await guard_ok.verify_and_clamp(50, 50, (0, 0, 800, 600)) == (50, 50)
    with pytest.raises(ValueError):
        await guard_ok.verify_and_clamp(900, 50, (0, 0, 800, 600))


@pytest.mark.asyncio
async def test_adapter_blocks_vision_when_flag_off():
    adapter = BrowserAdapter()
    task = Task(
        workflow_id=uuid4(),
        task_name="Blocked vision",
        description="Test vision flag off",
        category=TaskCategory.BROWSER,
        required_tool="browser_automation",
        expected_output="Blocked",
        inputs={
            "action": "click",
            "css": "#missing",
            "enable_dom_browser": True,
            "vision_fallback": True,
        },
    )
    res = await adapter.execute(task)
    assert res.success is False
    assert "disabled" in res.error.error_message.lower()


@pytest.mark.asyncio
async def test_stop_control_and_dry_run():
    server, base_url = start_fixture_server()
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(f"{base_url}/login.html")

            # Dry-run with broken locator
            async def dummy_proposer(png, req, w, h, dpr):
                assert len(png) > 100
                return VisionProposal(
                    action="click", x=100, y=100, reason="dry-run test"
                )

            ex_dry = VisionFallbackExecutor(page, dry_run=True, proposer=dummy_proposer)
            log = await ex_dry.execute_step(
                BrowserActionRequest(
                    action=BrowserActionType.CLICK,
                    locator=LocatorSpec(css="#broken_id"),
                    timeout_ms=300,
                )
            )
            assert log.mode == "dry_run"
            assert log.redacted_boxes >= 1  # password field redacted

            # STOP control
            ex_stop = VisionFallbackExecutor(page, proposer=dummy_proposer)
            ex_stop.stop()
            with pytest.raises(InterruptedError):
                await ex_stop.execute_step(
                    BrowserActionRequest(
                        action=BrowserActionType.CLICK,
                        locator=LocatorSpec(css="#broken_id"),
                    )
                )
            await browser.close()
    finally:
        server.shutdown()


@pytest.mark.asyncio
async def test_phase2_broken_dom_locators_20_runs_each():
    """Solves fixture tasks via vision mouse/keyboard fallback when DOM locators are deliberately broken."""
    server, base_url = start_fixture_server()
    results = {
        "broken_login": 0,
        "broken_signup": 0,
        "broken_wizard": 0,
        "broken_overlays": 0,
    }

    async def element_center(page, css_sel):
        box = await page.locator(css_sel).first.bounding_box()
        return (box["x"] + box["width"] / 2.0, box["y"] + box["height"] / 2.0)

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            for _ in range(20):
                context = await browser.new_context(
                    viewport={"width": 1280, "height": 720}
                )
                page = await context.new_page()

                async def make_proposer(
                    target_css: str, action_type: str, val: str = None
                ):
                    async def _prop(redacted_png, req, w, h, dpr):
                        cx, cy = await element_center(page, target_css)
                        return VisionProposal(
                            action=action_type,
                            x=cx * dpr,
                            y=cy * dpr,
                            in_screenshot_pixels=True,
                            value=val,
                            reason="visual target",
                        )

                    return _prop

                # 1. Broken-locator Login
                try:
                    await page.goto(f"{base_url}/login.html")
                    for css_real, act, val, post in [
                        ("#email", "type", "demo@example.com", None),
                        ("#pwd", "type", "demo1234", None),
                        (
                            "button[type='submit']",
                            "click",
                            None,
                            PostconditionSpec(
                                type=PostconditionType.TEXT_VISIBLE,
                                expected="Welcome, Demo User",
                            ),
                        ),
                    ]:
                        ex = VisionFallbackExecutor(
                            page, proposer=await make_proposer(css_real, act, val)
                        )
                        # Deliberately pass broken CSS selector so DOM-first fails and triggers vision fallback
                        req = BrowserActionRequest(
                            action=(
                                BrowserActionType.TYPE
                                if act == "type"
                                else BrowserActionType.CLICK
                            ),
                            locator=LocatorSpec(css="#deliberately_broken_id"),
                            value=val,
                            timeout_ms=200,
                            postcondition=post,
                        )
                        log = await ex.execute_step(req)
                        assert log.mode == "vision_fallback"
                        assert log.redacted_boxes >= 1
                    results["broken_login"] += 1
                except Exception:
                    pass

                # 2. Broken-locator Signup
                try:
                    await page.goto(f"{base_url}/signup.html")
                    for css_real, act, val, post in [
                        ("#fullname", "type", "Alice Vision", None),
                        ("#terms", "click", None, None),
                        (
                            "button[type='submit']",
                            "click",
                            None,
                            PostconditionSpec(
                                type=PostconditionType.TEXT_VISIBLE,
                                expected="Account created for Alice Vision (developer)",
                            ),
                        ),
                    ]:
                        ex = VisionFallbackExecutor(
                            page, proposer=await make_proposer(css_real, act, val)
                        )
                        req = BrowserActionRequest(
                            action=(
                                BrowserActionType.TYPE
                                if act == "type"
                                else BrowserActionType.CLICK
                            ),
                            locator=LocatorSpec(css="#deliberately_broken_signup"),
                            value=val,
                            timeout_ms=200,
                            postcondition=post,
                        )
                        log = await ex.execute_step(req)
                        assert log.mode == "vision_fallback"
                    results["broken_signup"] += 1
                except Exception:
                    pass

                # 3. Broken-locator Wizard
                try:
                    await page.goto(f"{base_url}/wizard.html")
                    for css_real, act, val, post in [
                        ("#org", "type", "PhoenixVision", None),
                        ("#step1 button", "click", None, None),
                        (
                            "#step2 button",
                            "click",
                            None,
                            PostconditionSpec(
                                type=PostconditionType.TEXT_VISIBLE,
                                expected="Wizard Complete: PhoenixVision / local",
                            ),
                        ),
                    ]:
                        ex = VisionFallbackExecutor(
                            page, proposer=await make_proposer(css_real, act, val)
                        )
                        req = BrowserActionRequest(
                            action=(
                                BrowserActionType.TYPE
                                if act == "type"
                                else BrowserActionType.CLICK
                            ),
                            locator=LocatorSpec(css="#deliberately_broken_wizard"),
                            value=val,
                            timeout_ms=200,
                            postcondition=post,
                        )
                        log = await ex.execute_step(req)
                        assert log.mode == "vision_fallback"
                    results["broken_wizard"] += 1
                except Exception:
                    pass

                # 4. Broken-locator Overlays
                try:
                    await page.goto(f"{base_url}/overlays.html")
                    for css_real, post in [
                        ("#modal button", None),
                        ("#cookie-banner button", None),
                        (
                            "button:has-text('Proceed')",
                            PostconditionSpec(
                                type=PostconditionType.TEXT_VISIBLE,
                                expected="Action Confirmed",
                            ),
                        ),
                    ]:
                        ex = VisionFallbackExecutor(
                            page, proposer=await make_proposer(css_real, "click")
                        )
                        req = BrowserActionRequest(
                            action=BrowserActionType.CLICK,
                            locator=LocatorSpec(css="#deliberately_broken_overlay"),
                            timeout_ms=200,
                            postcondition=post,
                        )
                        log = await ex.execute_step(req)
                        assert log.mode == "vision_fallback"
                    results["broken_overlays"] += 1
                except Exception:
                    pass

                await context.close()
            await browser.close()
    finally:
        server.shutdown()

    print("\n=== PHASE 2 BROKEN-LOCATOR ACCEPTANCE RESULTS (20 runs each) ===")
    for k, v in results.items():
        print(f"  {k}: {v}/20 ({v/20*100:.1f}%)")
        assert v == 20, f"Task {k} scored {v}/20"
