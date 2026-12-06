"""Typed DOM-first browser action contracts and risk mappings (Phase 1)."""

from enum import Enum
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field

from shared.contracts.permission import RiskLevel


class BrowserActionType(str, Enum):
    OPEN_URL = "open_url"
    CLICK = "click"
    TYPE = "type"
    SELECT = "select"
    CHECK = "check"
    UPLOAD_FILE = "upload_file"
    PRESS_KEY = "press_key"
    WAIT_FOR = "wait_for"
    EXTRACT_TEXT = "extract_text"
    SWITCH_TAB = "switch_tab"
    HANDLE_FRAME = "handle_frame"
    SCREENSHOT = "screenshot"


class LocatorSpec(BaseModel):
    """Accessibility-first element locator with CSS/XPath fallback."""

    role: Optional[str] = None
    name: Optional[str] = None
    label: Optional[str] = None
    placeholder: Optional[str] = None
    text: Optional[str] = None
    css: Optional[str] = None
    xpath: Optional[str] = None


class PostconditionType(str, Enum):
    URL_CONTAINS = "url_contains"
    VALUE_EQUALS = "value_equals"
    CHECKED_EQUALS = "checked_equals"
    TEXT_VISIBLE = "text_visible"
    ELEMENT_VISIBLE = "element_visible"
    ELEMENT_HIDDEN = "element_hidden"
    NON_EMPTY = "non_empty"


class PostconditionSpec(BaseModel):
    """Expected postcondition verified after an action executes."""

    type: PostconditionType
    target: Optional[LocatorSpec] = None
    expected: Optional[Union[str, bool]] = None
    timeout_ms: int = 5000


class BrowserActionRequest(BaseModel):
    """Typed browser action payload with optional postcondition."""

    action: BrowserActionType
    url: Optional[str] = None
    locator: Optional[LocatorSpec] = None
    value: Optional[str] = None
    checked: bool = True
    file_path: Optional[str] = None
    key: Optional[str] = None
    tab_index: Optional[int] = None
    frame_selector: Optional[str] = None
    timeout_ms: int = 10000
    full_page: bool = False
    is_submit: bool = False
    is_critical: bool = False
    postcondition: Optional[PostconditionSpec] = None


class BrowserObservation(BaseModel):
    """Accessibility snapshot + screenshot observation."""

    url: str
    title: str
    aria_snapshot: str = ""
    screenshot_b64: Optional[str] = None


class BrowserActionOutcome(BaseModel):
    """Structured result of a typed browser action and postcondition check."""

    action: BrowserActionType
    success: bool
    extracted_text: Optional[str] = None
    postcondition_passed: bool = True
    observation: Optional[BrowserObservation] = None
    details: Dict[str, Any] = Field(default_factory=dict)


def get_action_risk_level(req: BrowserActionRequest) -> RiskLevel:
    """Maps a typed browser action to its Permission Manager risk level."""
    if req.is_critical:
        return RiskLevel.CRITICAL
    if req.action == BrowserActionType.UPLOAD_FILE or (
        req.action == BrowserActionType.CLICK and req.is_submit
    ):
        return RiskLevel.HIGH
    if req.action in (
        BrowserActionType.OPEN_URL,
        BrowserActionType.CLICK,
        BrowserActionType.TYPE,
        BrowserActionType.SELECT,
        BrowserActionType.CHECK,
        BrowserActionType.PRESS_KEY,
    ):
        return RiskLevel.MEDIUM
    return RiskLevel.LOW
