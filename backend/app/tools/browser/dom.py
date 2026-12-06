import base64
import logging
from typing import Any, Dict, Optional, Union

from playwright.async_api import FrameLocator, Locator, Page
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from pydantic import BaseModel, Field
from shared.contracts.browser_actions import (
    BrowserActionOutcome,
    BrowserActionRequest,
    BrowserActionType,
    BrowserObservation,
    LocatorSpec,
    PostconditionSpec,
    PostconditionType,
)

logger = logging.getLogger(__name__)


JS_INSPECT_ELEMENT_SCRIPT = (
    "(el) => {\n"
    "    const attrs = {};\n"
    "    for (const attr of el.attributes) {\n"
    "        attrs[attr.name] = attr.value;\n"
    "    }\n"
    "    return {\n"
    "        tagName: el.tagName.toLowerCase(),\n"
    "        text: el.innerText || el.textContent || '',\n"
    "        attributes: attrs\n"
    "    };\n"
    "}"
)


class DOMAutomationError(Exception):
    """Base exception for DOM automation errors."""

    pass


class ElementNotFoundError(DOMAutomationError):
    """Raised when an element cannot be found."""

    pass


class StaleElementError(DOMAutomationError):
    """Raised when an element is no longer attached to the DOM."""

    pass


class DOMElement(BaseModel):
    """Abstraction representing a DOM element's state."""

    selector: str
    tag_name: str
    text: str = ""
    is_visible: bool
    is_enabled: bool
    attributes: Dict[str, str] = Field(default_factory=dict)


class DOMAutomation:
    """
    Provides safe, structured DOM-level interactions using Playwright.
    Encapsulates Playwright specifics to prevent exposing internals.
    """

    def __init__(self, page: Page):
        self._page = page
        self._active_frame: Optional[FrameLocator] = None

    def _validate_selector(self, selector: str) -> None:
        """Validates that a selector is not empty."""
        if not selector or not selector.strip():
            raise ValueError("Selector cannot be empty.")

    async def _get_locator(self, selector: str, timeout: int = 5000) -> Locator:
        """
        Safely gets a locator for a selector.
        Raises ElementNotFoundError if the element doesn't appear within the timeout.
        """
        self._validate_selector(selector)
        try:
            locator = self._page.locator(selector).first
            await locator.wait_for(state="attached", timeout=timeout)
            return locator
        except PlaywrightTimeoutError:
            raise ElementNotFoundError(
                f"Element not found within {timeout}ms: {selector}"
            )
        except Exception as e:
            if "Target closed" in str(e) or "Node is detached" in str(e):
                raise StaleElementError(f"Element became stale: {selector}")
            raise DOMAutomationError(f"Error locating element '{selector}': {str(e)}")

    async def inspect_element(self, selector: str, timeout: int = 5000) -> DOMElement:
        """Inspects an element and returns its structured state."""
        locator = await self._get_locator(selector, timeout)

        try:
            # We use evaluate to safely pull all attributes and basic properties
            element_data = await locator.evaluate(JS_INSPECT_ELEMENT_SCRIPT)

            is_visible = await locator.is_visible()
            is_enabled = await locator.is_enabled()

            return DOMElement(
                selector=selector,
                tag_name=element_data["tagName"],
                text=element_data["text"].strip(),
                is_visible=is_visible,
                is_enabled=is_enabled,
                attributes=element_data["attributes"],
            )
        except Exception as e:
            if "Target closed" in str(e) or "Node is detached" in str(e):
                raise StaleElementError(
                    f"Element became stale during inspection: {selector}"
                )
            raise DOMAutomationError(
                f"Failed to inspect element '{selector}': {str(e)}"
            )

    async def click_element(self, selector: str, timeout: int = 5000) -> None:
        """Clicks an element safely."""
        locator = await self._get_locator(selector, timeout)
        try:
            await locator.wait_for(state="visible", timeout=timeout)
            await locator.click(timeout=timeout)
        except PlaywrightTimeoutError:
            raise ElementNotFoundError(
                f"Element not visible or clickable within {timeout}ms: {selector}"
            )
        except Exception as e:
            if "Target closed" in str(e) or "Node is detached" in str(e):
                raise StaleElementError(
                    f"Element became stale during click: {selector}"
                )
            raise DOMAutomationError(f"Failed to click element '{selector}': {str(e)}")

    async def fill_element(self, selector: str, text: str, timeout: int = 5000) -> None:
        """Fills an input element safely."""
        locator = await self._get_locator(selector, timeout)
        try:
            await locator.wait_for(state="visible", timeout=timeout)
            await locator.fill(text, timeout=timeout)
        except PlaywrightTimeoutError:
            raise ElementNotFoundError(
                f"Element not visible or fillable within {timeout}ms: {selector}"
            )
        except Exception as e:
            if "Target closed" in str(e) or "Node is detached" in str(e):
                raise StaleElementError(f"Element became stale during fill: {selector}")
            raise DOMAutomationError(f"Failed to fill element '{selector}': {str(e)}")

    async def extract_text(self, selector: str, timeout: int = 5000) -> str:
        """Extracts text content from an element safely."""
        locator = await self._get_locator(selector, timeout)
        try:
            return (await locator.inner_text()).strip()
        except Exception as e:
            if "Target closed" in str(e) or "Node is detached" in str(e):
                raise StaleElementError(
                    f"Element became stale during text extraction: {selector}"
                )
            raise DOMAutomationError(
                f"Failed to extract text from '{selector}': {str(e)}"
            )

    def _scope(self) -> Union[Page, FrameLocator]:
        return self._active_frame if self._active_frame is not None else self._page

    def resolve_locator(
        self, spec: LocatorSpec, scope: Optional[Union[Page, FrameLocator]] = None
    ) -> Locator:
        """Resolves an element by accessibility role, label, placeholder, text, then CSS/XPath fallback."""
        root = scope if scope is not None else self._scope()
        if spec.role:
            kwargs = {"name": spec.name} if spec.name else {}
            return root.get_by_role(spec.role, **kwargs).first
        if spec.label:
            return root.get_by_label(spec.label).first
        if spec.placeholder:
            return root.get_by_placeholder(spec.placeholder).first
        if spec.text:
            return root.get_by_text(spec.text).first
        if spec.css:
            return root.locator(spec.css).first
        if spec.xpath:
            prefix = "" if spec.xpath.startswith("xpath=") else "xpath="
            return root.locator(f"{prefix}{spec.xpath}").first
        raise ValueError("LocatorSpec must specify at least one locator strategy.")

    async def observe(self, include_screenshot: bool = True) -> BrowserObservation:
        """Captures accessibility snapshot plus optional screenshot."""
        aria = ""
        try:
            aria = await self._page.locator("body").aria_snapshot()
        except Exception as e:
            logger.debug(f"aria_snapshot fallback empty: {e}")

        shot_b64: Optional[str] = None
        if include_screenshot:
            raw_bytes = await self._page.screenshot(type="png")
            shot_b64 = base64.b64encode(raw_bytes).decode("ascii")

        return BrowserObservation(
            url=self._page.url,
            title=await self._page.title(),
            aria_snapshot=aria,
            screenshot_b64=shot_b64,
        )

    async def verify_postcondition(self, spec: PostconditionSpec) -> None:
        """Verifies an action postcondition; raises DOMAutomationError on mismatch."""
        timeout = spec.timeout_ms
        if spec.type == PostconditionType.URL_CONTAINS:
            expected = str(spec.expected or "")
            if expected not in self._page.url:
                raise DOMAutomationError(
                    f"Postcondition failed: URL '{self._page.url}' does not contain '{expected}'"
                )
            return

        if spec.type == PostconditionType.TEXT_VISIBLE:
            expected = str(spec.expected or "")
            loc = (
                self.resolve_locator(spec.target)
                if spec.target
                else self._scope().get_by_text(expected).first
            )
            try:
                await loc.wait_for(state="visible", timeout=timeout)
            except PlaywrightTimeoutError:
                raise DOMAutomationError(
                    f"Postcondition failed: text '{expected}' not visible within {timeout}ms"
                )
            return

        if not spec.target:
            raise ValueError(
                f"Postcondition {spec.type} requires a target LocatorSpec."
            )

        loc = self.resolve_locator(spec.target)
        if spec.type == PostconditionType.ELEMENT_VISIBLE:
            try:
                await loc.wait_for(state="visible", timeout=timeout)
            except PlaywrightTimeoutError:
                raise DOMAutomationError(
                    f"Postcondition failed: element not visible within {timeout}ms"
                )
        elif spec.type == PostconditionType.ELEMENT_HIDDEN:
            try:
                await loc.wait_for(state="hidden", timeout=timeout)
            except PlaywrightTimeoutError:
                raise DOMAutomationError(
                    f"Postcondition failed: element still visible after {timeout}ms"
                )
        elif spec.type == PostconditionType.VALUE_EQUALS:
            actual = await loc.input_value(timeout=timeout)
            if actual != str(spec.expected or ""):
                raise DOMAutomationError(
                    f"Postcondition failed: input value '{actual}' != '{spec.expected}'"
                )
        elif spec.type == PostconditionType.CHECKED_EQUALS:
            actual = await loc.is_checked(timeout=timeout)
            if actual != bool(spec.expected):
                raise DOMAutomationError(
                    f"Postcondition failed: checked={actual} != {spec.expected}"
                )
        elif spec.type == PostconditionType.NON_EMPTY:
            txt = (await loc.inner_text(timeout=timeout)).strip()
            if not txt:
                raise DOMAutomationError(
                    "Postcondition failed: extracted text is empty"
                )

    async def execute_typed_action(
        self, req: BrowserActionRequest, capture_observation: bool = False
    ) -> BrowserActionOutcome:
        """Executes a typed DOM-first browser action and verifies its postcondition."""
        t = req.timeout_ms
        extracted: Optional[str] = None
        details: Dict[str, Any] = {}

        if req.action == BrowserActionType.OPEN_URL:
            if not req.url:
                raise ValueError("open_url requires url")
            await self._page.goto(req.url, wait_until="domcontentloaded", timeout=t)
            details["url"] = self._page.url

        elif req.action == BrowserActionType.CLICK:
            if not req.locator:
                raise ValueError("click requires locator")
            loc = self.resolve_locator(req.locator)
            await loc.wait_for(state="visible", timeout=t)
            await loc.click(timeout=t)

        elif req.action == BrowserActionType.TYPE:
            if not req.locator:
                raise ValueError("type requires locator")
            loc = self.resolve_locator(req.locator)
            await loc.wait_for(state="visible", timeout=t)
            await loc.fill(req.value or "", timeout=t)

        elif req.action == BrowserActionType.SELECT:
            if not req.locator:
                raise ValueError("select requires locator")
            loc = self.resolve_locator(req.locator)
            await loc.wait_for(state="visible", timeout=t)
            await loc.select_option(req.value or "", timeout=t)

        elif req.action == BrowserActionType.CHECK:
            if not req.locator:
                raise ValueError("check requires locator")
            loc = self.resolve_locator(req.locator)
            await loc.wait_for(state="visible", timeout=t)
            if req.checked:
                await loc.check(timeout=t)
            else:
                await loc.uncheck(timeout=t)

        elif req.action == BrowserActionType.UPLOAD_FILE:
            if not req.locator or not req.file_path:
                raise ValueError("upload_file requires locator and file_path")
            loc = self.resolve_locator(req.locator)
            await loc.set_input_files(req.file_path, timeout=t)

        elif req.action == BrowserActionType.PRESS_KEY:
            if not req.key:
                raise ValueError("press_key requires key")
            if req.locator:
                loc = self.resolve_locator(req.locator)
                await loc.press(req.key, timeout=t)
            else:
                await self._page.keyboard.press(req.key)

        elif req.action == BrowserActionType.WAIT_FOR:
            if not req.locator:
                raise ValueError("wait_for requires locator")
            loc = self.resolve_locator(req.locator)
            await loc.wait_for(state="visible", timeout=t)

        elif req.action == BrowserActionType.EXTRACT_TEXT:
            if req.locator:
                loc = self.resolve_locator(req.locator)
                await loc.wait_for(state="visible", timeout=t)
                extracted = (await loc.inner_text(timeout=t)).strip()
            else:
                extracted = (
                    await self._page.locator("body").inner_text(timeout=t)
                ).strip()

        elif req.action == BrowserActionType.SWITCH_TAB:
            pages = self._page.context.pages
            idx = req.tab_index if req.tab_index is not None else 0
            if idx < 0 or idx >= len(pages):
                raise DOMAutomationError(
                    f"Tab index {idx} out of range (total={len(pages)})"
                )
            self._page = pages[idx]
            self._active_frame = None
            await self._page.bring_to_front()
            details["tab_index"] = idx

        elif req.action == BrowserActionType.HANDLE_FRAME:
            if req.frame_selector:
                self._active_frame = self._page.frame_locator(req.frame_selector)
                details["frame_selector"] = req.frame_selector
            else:
                self._active_frame = None
                details["frame_selector"] = None

        elif req.action == BrowserActionType.SCREENSHOT:
            capture_observation = True

        if req.postcondition is not None:
            await self.verify_postcondition(req.postcondition)

        obs = (
            await self.observe(include_screenshot=capture_observation)
            if capture_observation
            else None
        )
        return BrowserActionOutcome(
            action=req.action,
            success=True,
            extracted_text=extracted,
            postcondition_passed=True,
            observation=obs,
            details=details,
        )
