from __future__ import annotations

import re
from typing import Any


COMMAND_TABLE: dict[str, dict[str, Any]] = {
    "new_tab": {"category": "tabs", "method": "cdp", "confirm": False, "synonyms": ["open new tab", "open a tab", "new tab please", "new tab"]},
    "close_tab": {"category": "tabs", "method": "cdp", "confirm": False, "synonyms": ["close tab", "close this", "close it", "kill the tab"]},
    "close_other_tabs": {"category": "tabs", "method": "cdp", "confirm": True, "synonyms": ["close other tabs", "close all other tabs"]},
    "reopen_closed_tab": {"category": "tabs", "method": "os_shortcut", "shortcut": "Ctrl+Shift+T", "confirm": False, "synonyms": ["reopen closed tab", "reopen the last tab"]},
    "next_tab": {"category": "tabs", "method": "cdp", "confirm": False, "synonyms": ["next tab"]},
    "prev_tab": {"category": "tabs", "method": "cdp", "confirm": False, "synonyms": ["previous tab", "prev tab"]},
    "list_tabs": {"category": "tabs", "method": "cdp", "confirm": False, "synonyms": ["what tabs are open", "list tabs", "show tabs"]},
    "back": {"category": "nav", "method": "cdp", "confirm": False, "synonyms": ["go back", "back"]},
    "forward": {"category": "nav", "method": "cdp", "confirm": False, "synonyms": ["go forward", "forward"]},
    "reload": {"category": "nav", "method": "cdp", "confirm": False, "synonyms": ["reload", "refresh"]},
    "bookmarks": {"category": "chrome", "method": "cdp_url", "url": "chrome://bookmarks", "fallback_shortcut": "Ctrl+Shift+O", "confirm": False, "synonyms": ["open bookmarks", "go to my bookmarks", "bookmarks"]},
    "history": {"category": "chrome", "method": "cdp_url", "url": "chrome://history", "fallback_shortcut": "Ctrl+H", "confirm": False, "synonyms": ["open history", "show history", "history"]},
    "downloads": {"category": "chrome", "method": "cdp_url", "url": "chrome://downloads", "fallback_shortcut": "Ctrl+J", "confirm": False, "synonyms": ["open downloads", "downloads"]},
    "devtools": {"category": "chrome", "method": "os_shortcut", "shortcut": "F12", "confirm": True, "synonyms": ["open devtools", "devtools", "inspect"]},
    "incognito": {"category": "window", "method": "os_shortcut", "shortcut": "Ctrl+Shift+N", "confirm": True, "synonyms": ["new incognito window", "incognito"]},
    "help": {"category": "meta", "method": "builtin", "confirm": False, "synonyms": ["what can you do", "help", "commands"]},
}


def parse_browser_command(utterance: str) -> dict[str, Any]:
    low = re.sub(r"\s+", " ", (utterance or "").strip().lower())
    if low == "blank tab" or "blank tab" in low:
        return {"command": "new_tab", "url": "about:blank", "confirm": False, "method": "cdp"}
    for cmd_id, meta in COMMAND_TABLE.items():
        for syn in meta["synonyms"]:
            if low == syn or low.startswith(syn + " ") or re.search(rf"\b{re.escape(syn)}\b", low):
                return {"command": cmd_id, **meta}
    return {"command": "unsupported", "message": f"I don't support '{utterance}' yet.", "nearest": ["open new tab", "close tab", "open bookmarks", "what tabs are open"]}


def resolve_new_tab_url(utterance: str = "", config_url: str = "https://www.google.com") -> str:
    if "blank tab" in (utterance or "").lower():
        return "about:blank"
    return config_url or "https://www.google.com"


def help_text() -> str:
    by_cat: dict[str, list[str]] = {}
    for cmd_id, meta in COMMAND_TABLE.items():
        by_cat.setdefault(meta["category"], []).append(cmd_id)
    return " | ".join(f"{cat}: {', '.join(cmds)}" for cat, cmds in by_cat.items())
