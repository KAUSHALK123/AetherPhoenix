"""Phase 2: Vision fallback, DPI coordinate mapping, screenshot redaction, and safe computer-use loop."""

import asyncio
import base64
import io
import logging
import re
import time
from typing import Any, Awaitable, Callable, List, Optional, Tuple

from PIL import Image, ImageDraw
from playwright.async_api import Page
from pydantic import BaseModel
from shared.contracts.browser_actions import (
    BrowserActionRequest,
)
from shared.contracts.permission import PermissionType, RiskLevel

from app.tools.browser.dom import DOMAutomation, DOMAutomationError

logger = logging.getLogger(__name__)

SENSITIVE_FIELD_PATTERN = re.compile(
    r"(password|passwd|pwd|otp|one[-_ ]?time|pin|cvv|cvc|card[-_ ]?num|credit[-_ ]?card|"
    r"aadhaar|pan[-_ ]?card|ssn|passport|bank[-_ ]?account|account[-_ ]?num)",
    re.IGNORECASE,
)


class BoundingBox(BaseModel):
    x: float
    y: float
    width: float
    height: float
    reason: str = ""


class VisionProposal(BaseModel):
    """Proposed computer-use action in CSS viewport or physical screenshot pixels."""

    action: str  # "click" | "type" | "select" | "check" | "press_key"
    x: Optional[float] = None
    y: Optional[float] = None
    in_screenshot_pixels: bool = False
    value: Optional[str] = None
    key: Optional[str] = None
    reason: str = ""


class ComputerUseStepLog(BaseModel):
    step: int
    mode: str  # "dom" | "vision_fallback" | "dry_run" | "stopped"
    action: str
    viewport_x: Optional[float] = None
    viewport_y: Optional[float] = None
    redacted_boxes: int = 0
    post_screenshot_b64: Optional[str] = None
    success: bool = True
    note: str = ""


def map_screenshot_to_viewport(
    px_x: float,
    px_y: float,
    dpr: float,
    viewport_width: int,
    viewport_height: int,
) -> Tuple[float, float]:
    """Converts physical screenshot pixels to clamped CSS viewport coordinates."""
    scale = dpr if dpr and dpr > 0 else 1.0
    css_x = px_x / scale
    css_y = px_y / scale
    clamped_x = max(0.0, min(float(max(1, viewport_width) - 1), css_x))
    clamped_y = max(0.0, min(float(max(1, viewport_height) - 1), css_y))
    return round(clamped_x, 2), round(clamped_y, 2)


def map_viewport_to_screenshot(
    css_x: float, css_y: float, dpr: float
) -> Tuple[float, float]:
    """Converts CSS viewport coordinates to physical screenshot pixels."""
    scale = dpr if dpr and dpr > 0 else 1.0
    return round(css_x * scale, 2), round(css_y * scale, 2)


async def detect_sensitive_boxes(page: Page) -> List[BoundingBox]:
    """Finds visible password, OTP, card, and ID fields on the page for screenshot redaction."""
    raw = await page.evaluate("""() => {
            const out = [];
            const els = document.querySelectorAll('input, textarea');
            for (const el of els) {
                const rect = el.getBoundingClientRect();
                if (rect.width <= 0 || rect.height <= 0) continue;
                const t = (el.getAttribute('type') || '').toLowerCase();
                const ac = (el.getAttribute('autocomplete') || '').toLowerCase();
                const meta = [
                    el.id || '', el.name || '', el.placeholder || '',
                    el.getAttribute('aria-label') || '', ac
                ].join(' ');
                out.push({
                    x: rect.x, y: rect.y, width: rect.width, height: rect.height,
                    isPassword: t === 'password' || ac.includes('cc-'),
                    meta: meta
                });
            }
            return out;
        }""")
    boxes: List[BoundingBox] = []
    for item in raw or []:
        if item.get("isPassword") or SENSITIVE_FIELD_PATTERN.search(
            item.get("meta", "")
        ):
            boxes.append(
                BoundingBox(
                    x=float(item["x"]),
                    y=float(item["y"]),
                    width=float(item["width"]),
                    height=float(item["height"]),
                    reason="sensitive_field",
                )
            )
    return boxes


def redact_screenshot(
    png_bytes: bytes, boxes: List[BoundingBox], dpr: float = 1.0
) -> bytes:
    """Blacks out sensitive field bounding boxes in PNG bytes before leaving the machine."""
    if not boxes:
        return png_bytes
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    draw = ImageDraw.Draw(img)
    scale = dpr if dpr and dpr > 0 else 1.0
    for box in boxes:
        x0 = max(0, int(box.x * scale))
        y0 = max(0, int(box.y * scale))
        x1 = min(img.width, int((box.x + box.width) * scale))
        y1 = min(img.height, int((box.y + box.height) * scale))
        if x1 > x0 and y1 > y0:
            draw.rectangle([x0, y0, x1, y1], fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class DesktopWindowGuard:
    """Guards OS-level desktop mouse/keyboard calls behind explicit permission and window bounds."""

    def __init__(self, permission_manager: Optional[Any] = None):
        self.permission_manager = permission_manager

    async def verify_and_clamp(
        self,
        x: float,
        y: float,
        allowed_bounds: Tuple[int, int, int, int],
        workflow_id: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> Tuple[int, int]:
        """Requires explicit OS permission and ensures (x, y) stays strictly inside allowed_bounds (l, t, w, h)."""
        if self.permission_manager is None:
            raise PermissionError(
                "OS-level desktop control requires an active PermissionManager."
            )
        res = self.permission_manager.check_permission(
            action="DesktopControl: OS mouse/keyboard",
            permission_type=PermissionType.DESKTOP_AUTOMATION,
            context={
                "workflow_id": workflow_id or "",
                "task_id": task_id or "",
                "risk_level": RiskLevel.HIGH.value,
            },
            workflow_id=workflow_id,
            task_id=task_id,
        )
        approved = await res if hasattr(res, "__await__") else bool(res)
        if not approved:
            raise PermissionError("Permission denied for OS-level desktop control.")

        left, top, width, height = allowed_bounds
        if not (left <= x < left + width and top <= y < top + height):
            raise ValueError(
                f"OS coordinate ({x}, {y}) is outside allowed window bounds {allowed_bounds}."
            )
        return int(x), int(y)


VisionProposer = Callable[
    [bytes, BrowserActionRequest, int, int, float], Awaitable[Optional[VisionProposal]]
]


async def default_local_candidate_proposer(
    redacted_png: bytes,
    req: BrowserActionRequest,
    viewport_w: int,
    viewport_h: int,
    dpr: float,
) -> Optional[VisionProposal]:
    """Deterministic local fallback proposer used when no external vision API key is configured."""
    return None


class VisionFallbackExecutor:
    """
    Executes browser actions DOM-first, falling back to screenshot-guided Playwright
    mouse/keyboard control only when DOM location fails.
    """

    def __init__(
        self,
        page: Page,
        max_steps: int = 10,
        timeout_seconds: float = 30.0,
        dry_run: bool = False,
        stop_event: Optional[asyncio.Event] = None,
        proposer: Optional[VisionProposer] = None,
    ):
        self.page = page
        self.dom = DOMAutomation(page)
        self.max_steps = max_steps
        self.timeout_seconds = timeout_seconds
        self.dry_run = dry_run
        self.stop_event = stop_event or asyncio.Event()
        self.proposer = proposer or default_local_candidate_proposer
        self.logs: List[ComputerUseStepLog] = []

    def stop(self) -> None:
        """Always-available STOP signal halting further actions."""
        self.stop_event.set()

    async def _viewport_info(self) -> Tuple[int, int, float]:
        info = await self.page.evaluate(
            "() => ({w: window.innerWidth || 1280, h: window.innerHeight || 720, dpr: window.devicePixelRatio || 1})"
        )
        return int(info["w"]), int(info["h"]), float(info["dpr"])

    async def execute_step(
        self, req: BrowserActionRequest, step_num: int = 1
    ) -> ComputerUseStepLog:
        """Runs DOM-first, then vision fallback if DOM fails, respecting STOP, budget, timeout, and dry-run."""
        if self.stop_event.is_set():
            log = ComputerUseStepLog(
                step=step_num,
                mode="stopped",
                action=req.action.value,
                success=False,
                note="Stopped by user",
            )
            self.logs.append(log)
            raise InterruptedError("Execution halted by STOP control.")

        if step_num > self.max_steps:
            raise TimeoutError(f"Step budget exceeded ({self.max_steps} steps).")

        # 1. DOM-first always
        try:
            if not self.dry_run:
                await self.dom.execute_typed_action(req)
                log = ComputerUseStepLog(
                    step=step_num, mode="dom", action=req.action.value, success=True
                )
                self.logs.append(log)
                return log
        except Exception as dom_err:
            logger.info(
                f"DOM-first failed for {req.action.value}, entering vision fallback: {dom_err}"
            )

        # 2. Vision fallback: capture -> redact -> propose -> execute (Playwright viewport) -> verify screenshot
        start = time.monotonic()
        vp_w, vp_h, dpr = await self._viewport_info()
        raw_png = await self.page.screenshot(type="png")
        boxes = await detect_sensitive_boxes(self.page)
        redacted_png = redact_screenshot(raw_png, boxes, dpr=dpr)

        if self.stop_event.is_set():
            raise InterruptedError("Execution halted by STOP control before proposal.")
        if (time.monotonic() - start) > self.timeout_seconds:
            raise TimeoutError("Vision fallback timed out before proposal.")

        proposal = await self.proposer(redacted_png, req, vp_w, vp_h, dpr)
        if proposal is None:
            raise DOMAutomationError(
                f"Vision fallback produced no proposal for {req.action.value}"
            )

        vx, vy = None, None
        if proposal.x is not None and proposal.y is not None:
            if proposal.in_screenshot_pixels:
                vx, vy = map_screenshot_to_viewport(
                    proposal.x, proposal.y, dpr, vp_w, vp_h
                )
            else:
                vx, vy = map_screenshot_to_viewport(
                    proposal.x, proposal.y, 1.0, vp_w, vp_h
                )

        if self.dry_run:
            log = ComputerUseStepLog(
                step=step_num,
                mode="dry_run",
                action=proposal.action,
                viewport_x=vx,
                viewport_y=vy,
                redacted_boxes=len(boxes),
                success=True,
                note=proposal.reason or "dry-run only",
            )
            self.logs.append(log)
            return log

        if self.stop_event.is_set():
            raise InterruptedError("Execution halted by STOP control before action.")

        if vx is not None and vy is not None:
            await self.page.mouse.move(vx, vy)
            await self.page.mouse.click(vx, vy)

        if proposal.action == "type" and (proposal.value or req.value) is not None:
            text_val = (
                proposal.value if proposal.value is not None else (req.value or "")
            )
            await self.page.keyboard.press("Control+A")
            await self.page.keyboard.type(text_val)
        elif proposal.action == "press_key" and (proposal.key or req.key):
            await self.page.keyboard.press(proposal.key or req.key or "")
        elif proposal.action == "select" and (proposal.value or req.value):
            await self.page.keyboard.type(proposal.value or req.value or "")
            await self.page.keyboard.press("Enter")

        if req.postcondition is not None:
            await self.dom.verify_postcondition(req.postcondition)

        post_raw = await self.page.screenshot(type="png")
        post_redacted = redact_screenshot(
            post_raw, await detect_sensitive_boxes(self.page), dpr=dpr
        )
        log = ComputerUseStepLog(
            step=step_num,
            mode="vision_fallback",
            action=proposal.action,
            viewport_x=vx,
            viewport_y=vy,
            redacted_boxes=len(boxes),
            post_screenshot_b64=base64.b64encode(post_redacted).decode("ascii"),
            success=True,
            note=proposal.reason,
        )
        self.logs.append(log)
        return log
