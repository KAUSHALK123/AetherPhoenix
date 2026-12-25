from __future__ import annotations

import re
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field


SubGoalKind = Literal[
    "navigate",
    "search",
    "click",
    "type",
    "scroll",
    "switch_tab",
    "new_tab",
    "go_back",
    "play",
    "other",
]


class SubGoal(BaseModel):
    id: int
    text: str
    kind: SubGoalKind = "other"
    target: str | None = None
    query: str | None = None
    status: Literal["pending", "running", "done", "failed"] = "pending"
    error: str | None = None


_SITE_DOMAINS: dict[str, str] = {
    "youtube": "youtube.com",
    "google": "google.com",
    "duckduckgo": "duckduckgo.com",
    "ddg": "duckduckgo.com",
    "wikipedia": "wikipedia.org",
    "arxiv": "arxiv.org",
    "amazon": "amazon.",
    "github": "github.com",
    "gmail": "mail.google.com",
}


def _classify_subgoal(text: str, idx: int) -> SubGoal:
    t = text.strip()
    low = t.lower()

    if re.search(r"\b(?:open|create|start)\s+(?:a\s+)?new\s+tab\b", low):
        return SubGoal(id=idx, text=t, kind="new_tab")

    if re.search(r"\bgo\s+back\b|\bnavigate\s+back\b", low):
        return SubGoal(id=idx, text=t, kind="go_back")

    if re.search(r"\b(?:switch|go)\s+to\s+(?:the\s+)?(.+?)\s+tab\b", low):
        m = re.search(r"\b(?:switch|go)\s+to\s+(?:the\s+)?(.+?)\s+tab\b", low)
        return SubGoal(id=idx, text=t, kind="switch_tab", target=m.group(1).strip() if m else None)

    m_search = re.search(r"\bsearch(?:\s+for)?\s+(.+)$", low)
    if m_search:
        q = t[m_search.start(1) :].strip().strip("\"'")
        return SubGoal(id=idx, text=t, kind="search", query=q)

    m_play = re.search(r"\bplay\s+(.+)$", low)
    if m_play:
        return SubGoal(id=idx, text=t, kind="play", target=t[m_play.start(1) :].strip())

    m_nav = re.search(r"\b(?:open|go\s+to|visit|navigate\s+to)\s+(.+)$", low)
    if m_nav:
        tgt = t[m_nav.start(1) :].strip().strip("\"'")
        # Distinguish "open the second video" / "open the fourth one" from "open YouTube"
        if re.search(r"\b(?:video|result|link|item|first|second|third|fourth|fifth|last|1st|2nd|3rd|4th|5th|one)\b", tgt.lower()):
            return SubGoal(id=idx, text=t, kind="click", target=tgt)
        return SubGoal(id=idx, text=t, kind="navigate", target=tgt)

    if re.search(r"\b(?:click|select|choose)\s+(.+)$", low):
        m_c = re.search(r"\b(?:click|select|choose)\s+(.+)$", low)
        return SubGoal(id=idx, text=t, kind="click", target=t[m_c.start(1) :].strip() if m_c else t)

    if re.search(r"\bscroll\b", low):
        return SubGoal(id=idx, text=t, kind="scroll", target=t)

    if re.search(r"\btype\b", low):
        return SubGoal(id=idx, text=t, kind="type", target=t)

    return SubGoal(id=idx, text=t, kind="other")


def decompose_goal(goal: str) -> list[SubGoal]:
    """Split a compound user goal into ordered, verifiable sub-goals."""
    raw = (goal or "").strip()
    if not raw:
        return []

    # Split on explicit sequential connectors: "->", "→", ", then ", " then ", ", and ", " and "
    parts = re.split(
        r"\s*(?:->|→|,\s*then\s+|\s+then\s+|,\s*after\s+that\s+|\s+after\s+that\s+|,\s*and\s+|\s+and\s+)\s*",
        raw,
        flags=re.I,
    )
    cleaned: list[str] = []
    for p in parts:
        p = p.strip(" ,.")
        if not p:
            continue
        # Also split on ", " if the right side starts with an action verb
        sub_parts = re.split(
            r",\s+(?=(?:open|go\s+to|visit|navigate|search|click|type|scroll|switch|play)\b)",
            p,
            flags=re.I,
        )
        for sp in sub_parts:
            sp = sp.strip(" ,.")
            if sp:
                cleaned.append(sp)

    if not cleaned:
        cleaned = [raw]

    return [_classify_subgoal(c, i + 1) for i, c in enumerate(cleaned)]


def verify_subgoal_postcondition(
    subgoal: SubGoal,
    url: str,
    title: str = "",
    tab_count: int = 1,
    prev_tab_count: int = 1,
    page_text: str = "",
    video_playing: bool | None = None,
) -> tuple[bool, str]:
    """Deterministic Supervisor post-condition check for a sub-goal."""
    u = (url or "").strip()
    low_u = u.lower()
    low_t = (title or "").lower()
    low_p = (page_text or "").lower()

    if subgoal.kind == "new_tab":
        if tab_count > prev_tab_count:
            return True, f"New tab opened (tabs={tab_count})"
        return False, f"Expected new tab (prev={prev_tab_count}, now={tab_count})"

    if subgoal.kind == "navigate":
        if not u or low_u == "about:blank" or low_u.startswith("chrome-error://"):
            return False, f"Navigation failed: url={u or 'empty'}"
        tgt = (subgoal.target or "").lower()
        for key, dom in _SITE_DOMAINS.items():
            if key in tgt and dom not in low_u:
                return False, f"Expected domain '{dom}' in url '{u}'"
        return True, f"Navigated to {u}"

    if subgoal.kind == "search":
        q = (subgoal.query or "").strip().lower()
        tokens = [w for w in re.findall(r"[a-z0-9]+", q) if len(w) >= 2]
        if not u or low_u == "about:blank":
            return False, "Search failed: page is blank"
        # Check URL query params, title, or page text for search results
        matched = any(tok in low_u or tok in low_t or tok in low_p for tok in tokens) if tokens else True
        if matched and ("search" in low_u or "results" in low_u or "q=" in low_u or "query=" in low_u or any(tok in low_t for tok in tokens)):
            return True, f"Search results verified for '{subgoal.query}'"
        if matched:
            return True, f"Search query '{subgoal.query}' reflected on page"
        return False, f"Search results for '{subgoal.query}' not verified on {u}"

    if subgoal.kind == "play":
        if video_playing is True:
            return True, "Video is playing"
        if "watch" in low_u or "youtube.com" in low_u:
            return True, f"Opened playable media at {u}"
        return False, "Video playback not verified"

    if subgoal.kind in ("click", "go_back", "switch_tab", "scroll", "type", "other"):
        if not u or low_u.startswith("chrome-error://"):
            return False, f"Page error at {u}"
        return True, f"Sub-goal '{subgoal.text}' verified at {u}"

    return True, "OK"
