from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ElementRef(BaseModel):
    """Stable reference to an element in an accessibility snapshot."""

    ref: str
    role: str
    name: str = ""
    value: Optional[str] = None
    frame_selector: Optional[str] = None
    nth: int = 0


class A11ySnapshot(BaseModel):
    """Structured accessibility-tree snapshot of the active browser page."""

    url: str
    title: str
    tree_text: str
    refs: Dict[str, ElementRef] = Field(default_factory=dict)
    tab_count: int = 1
    active_tab_index: int = 0
    last_dialog: Optional[Dict[str, str]] = None


class PostCondition(BaseModel):
    """Post-condition specification verified by Supervisor after browser steps."""

    url_contains: Optional[str] = None
    url_equals: Optional[str] = None
    title_contains: Optional[str] = None
    text_present: Optional[str] = None
    element_visible: Optional[str] = None
    downloaded_file_exists: bool = False
    min_download_bytes: int = 1


class BrowserStepResult(BaseModel):
    """Normalized execution result from BrowserAdapter."""

    success: bool
    action: str
    url: str = ""
    title: str = ""
    data: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    error_code: Optional[str] = None
    strategy_used: Optional[str] = None
    recovered: bool = False
    attempts: int = 1


class LLMFallbackConfig(BaseModel):
    """Configuration for optional off-by-default LLM fallback planner."""

    enabled: bool = False
    provider: str = "ollama"  # "ollama" | "openai" | "anthropic" | "openrouter"
    model: str = "qwen2.5:7b"
    base_url: Optional[str] = None
    api_key_env: str = "OPENAI_API_KEY"
    max_tokens: int = 300
    temperature: float = 0.0
