from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field


class ToolDescriptor(BaseModel):
    """Schema exposed to LLMPlanner for every registered Worker tool."""

    name: str
    description: str
    input_schema: dict[str, Any] = Field(default_factory=dict)
    risk_level: str = "LOW"
    category: str = "BROWSER"
    irreversible_actions: list[str] = Field(default_factory=list)


DEFAULT_TOOL_CATALOG: list[ToolDescriptor] = [
    ToolDescriptor(
        name="browser_automation",
        description=(
            "Drives Playwright browser via A11y refs or Set-of-Marks boxes: open, snapshot, click, fill/type, "
            "select, press, scroll, wait_for, switch_tab, close_tab, go_back, download, upload, extract_text. "
            "Use exact element refs (e.g. e3) from Active Page Interactive Elements whenever available; "
            "to pause/play a video use action='press' with key='k' or click '.ytp-play-button'."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "open",
                        "navigate",
                        "new_tab",
                        "snapshot",
                        "click",
                        "type",
                        "fill",
                        "select",
                        "press",
                        "scroll",
                        "wait_for",
                        "switch_tab",
                        "close_tab",
                        "go_back",
                        "download",
                        "upload",
                        "extract_text",
                    ],
                },
                "url": {"type": "string"},
                "target": {"type": ["string", "object"]},
                "value": {"type": "string"},
                "key": {"type": "string"},
                "mark_id": {"type": "integer"},
                "post_condition": {"type": "object"},
            },
            "required": ["action"],
        },
        risk_level="MEDIUM",
        category="BROWSER",
        irreversible_actions=["submit", "pay", "delete", "send", "purchase", "checkout"],
    ),
    ToolDescriptor(
        name="web_research_tool",
        description="Searches and synthesizes sources across the web, returning summary and cited source URLs.",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "max_results": {"type": "integer"},
            },
            "required": ["query"],
        },
        risk_level="LOW",
        category="WEB_RESEARCH",
    ),
    ToolDescriptor(
        name="file_explorer",
        description="Reads, lists, organizes, or deletes local files/folders inside permitted workspace paths.",
        input_schema={
            "type": "object",
            "properties": {
                "action": {"type": "string"},
                "path": {"type": "string"},
            },
            "required": ["action", "path"],
        },
        risk_level="HIGH",
        category="FILE_SYSTEM",
        irreversible_actions=["delete", "remove", "unlink", "overwrite"],
    ),
    ToolDescriptor(
        name="terminal_tool",
        description="Executes shell commands on the local environment with policy and approval enforcement.",
        input_schema={
            "type": "object",
            "properties": {
                "command": {"type": "string"},
            },
            "required": ["command"],
        },
        risk_level="HIGH",
        category="TERMINAL",
        irreversible_actions=["rm", "del", "git push", "send"],
    ),
]


def build_tool_catalog(registry: Any = None) -> list[ToolDescriptor]:
    """
    Combines dynamically registered tools from AetherPhoenix `ToolRegistry`
    with default schemas for built-in browser/research/desktop adapters.
    """
    by_name: dict[str, ToolDescriptor] = {t.name: t for t in DEFAULT_TOOL_CATALOG}
    if registry is not None and hasattr(registry, "list_all"):
        for tool in registry.list_all():
            tname = getattr(tool, "name", "")
            if not tname:
                continue
            existing = by_name.get(tname)
            by_name[tname] = ToolDescriptor(
                name=tname,
                description=getattr(tool, "description", "") or (existing.description if existing else tname),
                input_schema=existing.input_schema if existing else {"type": "object", "properties": {}},
                risk_level=existing.risk_level if existing else ("HIGH" if "delete" in tname else "MEDIUM"),
                category=existing.category if existing else "OTHER",
                irreversible_actions=existing.irreversible_actions if existing else [],
            )
    return list(by_name.values())


@dataclass
class SafetyDecision:
    requires_confirmation: bool
    reason: str
    risk_level: str
