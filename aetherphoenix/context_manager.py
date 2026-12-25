import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field


class SessionTurn(BaseModel):
    role: str  # user | assistant
    text: str
    source: str = "text"  # text | voice | edit
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class SessionAction(BaseModel):
    step: int
    action: str
    target: str = ""
    tool: str = "browser_automation"
    result: str = "ok"
    tab_index: int = 0
    url: str = ""


class TabState(BaseModel):
    tab_index: int = 0
    title: str = ""
    url: str = ""
    domain: str = ""


class ContextManager:
    """
    Maintains short-term conversational & browser state within a strict token budget (K-2).
    Tracks recent turns, recent actions, active/open tabs, last-acted tab, search/input refs,
    pending clarifications, and resolved references ("it", "there", "this site", "related to X").
    """

    def __init__(
        self,
        max_recent_turns: int = 6,
        max_recent_actions: int = 8,
        token_budget: int = 900,
    ) -> None:
        self.max_recent_turns = max_recent_turns
        self.max_recent_actions = max_recent_actions
        self.token_budget = token_budget  # approx 1 token ~= 4 chars
        self.turns: list[SessionTurn] = []
        self.actions: list[SessionAction] = []
        self.older_summary: str = ""
        self.open_tabs: list[TabState] = []
        self.active_tab: TabState = TabState()
        self.last_acted_tab_index: int | None = None
        self.current_goal: str = ""
        self.current_subgoal: str = ""
        self.pending_clarification: dict[str, Any] | None = None
        self.last_topic: str = ""
        self.last_query: str = ""
        self.last_url: str = ""
        self.current_results_list: list[dict[str, Any]] = []
        self.last_results_list: list[dict[str, Any]] = []
        self.opened_items: list[dict[str, Any]] = []

    def record_opened_item(
        self, title: str, url: str, ref: str = "", tab_id: int = 0, played: bool = True
    ) -> None:
        if not url or url == "about:blank":
            return
        self.opened_items = [x for x in self.opened_items if x.get("url") != url]
        self.opened_items.append(
            {
                "title": (title or "")[:100],
                "url": url,
                "ref": ref,
                "tab_id": tab_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "played": played,
            }
        )
        if len(self.opened_items) > 15:
            self.opened_items = self.opened_items[-15:]

    def update_result_items(self, items: list[dict[str, Any]] | None) -> None:
        if items:
            self.current_results_list = [dict(it) for it in items[:15]]
            self.last_results_list = list(self.current_results_list)
        else:
            self.current_results_list = []

    @staticmethod
    def _domain(url: str) -> str:
        try:
            return (urlparse(url).hostname or "").lower()
        except Exception:
            return ""

    @staticmethod
    def approx_tokens(text: str) -> int:
        return max(1, (len(text) + 3) // 4)

    def add_user_turn(self, text: str, source: str = "text") -> None:
        cleaned = (text or "").strip()
        if not cleaned:
            return
        self.turns.append(SessionTurn(role="user", text=cleaned, source=source))
        self.current_goal = cleaned
        # Extract topic hints for downstream reference resolution
        m_rel = re.search(r"(?:related to|about|on|for)\s+([A-Za-z0-9_+ .-]{2,40})", cleaned, re.I)
        if m_rel:
            self.last_topic = m_rel.group(1).strip().rstrip(".")
        elif not any(tok in cleaned.lower() for tok in ("it", "there", "this site", "second", "first")):
            self.last_topic = cleaned[:60]
        self._compact_turns()

    def add_assistant_turn(self, text: str) -> None:
        cleaned = (text or "").strip()
        if cleaned:
            self.turns.append(SessionTurn(role="assistant", text=cleaned[:180], source="assistant"))
            self._compact_turns()

    def record_action(
        self,
        action: str,
        target: str = "",
        tool: str = "browser_automation",
        result: str = "ok",
        url: str = "",
        tab_index: int | None = None,
    ) -> None:
        idx = self.active_tab.tab_index if tab_index is None else tab_index
        self.last_acted_tab_index = idx
        if url:
            self.last_url = url
        self.actions.append(
            SessionAction(
                step=len(self.actions) + 1,
                action=action,
                target=str(target)[:80],
                tool=tool,
                result=str(result)[:80],
                tab_index=idx,
                url=url[:140],
            )
        )
        if len(self.actions) > self.max_recent_actions * 2:
            self.actions = self.actions[-self.max_recent_actions :]

    def update_browser_state(
        self,
        active_url: str = "",
        active_title: str = "",
        active_tab_index: int = 0,
        open_tabs: list[dict[str, Any]] | None = None,
    ) -> None:
        if active_url:
            self.last_url = active_url
        self.active_tab = TabState(
            tab_index=active_tab_index,
            title=(active_title or "")[:90],
            url=active_url[:180],
            domain=self._domain(active_url),
        )
        if open_tabs is not None:
            self.open_tabs = [
                TabState(
                    tab_index=int(t.get("index", i)),
                    title=str(t.get("title", "") or "")[:70],
                    url=str(t.get("url", "") or "")[:140],
                    domain=self._domain(str(t.get("url", "") or "")),
                )
                for i, t in enumerate(open_tabs)
            ]

    def set_pending_clarification(self, question: str, options: list[str] | None = None, pending_scope: dict[str, Any] | None = None) -> None:
        self.pending_clarification = {
            "question": question,
            "options": list(options or []),
            "pending_scope": pending_scope or {},
        }

    def clear_pending_clarification(self) -> None:
        self.pending_clarification = None

    def resolve_references(self, text: str) -> dict[str, Any]:
        """Resolves pronouns, deictic phrases, ordinals ('second', '3rd', 'last'), and 'the one about X' (Bug 3)."""
        low = (text or "").lower()
        refs: dict[str, Any] = {}
        if re.search(r"\b(this site|this page|here|there|current tab)\b", low) and self.active_tab.url:
            refs["site_ref"] = f"{self.active_tab.title or self.active_tab.domain} ({self.active_tab.url})"
        if re.search(r"\b(it|that|this)\b", low) and (self.last_query or self.last_topic):
            refs["it_ref"] = self.last_query or self.last_topic
        m_rel = re.search(r"(?:related to|about)\s+([A-Za-z0-9_+ .-]{2,40})", text or "", re.I)
        if m_rel:
            refs["vague_topic"] = m_rel.group(1).strip().rstrip(".")

        pool = self.current_results_list or self.last_results_list
        if pool:
            ord_map = {
                "first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3,
                "fourth": 4, "4th": 4, "fifth": 5, "5th": 5, "last": len(pool),
            }
            for word, idx1 in ord_map.items():
                if re.search(rf"\b{word}\b", low) and 1 <= idx1 <= len(pool):
                    chosen = pool[idx1 - 1]
                    refs["ordinal_match"] = {
                        "index": chosen.get("index", idx1),
                        "ref": chosen.get("ref", ""),
                        "title": chosen.get("title", ""),
                        "channel": chosen.get("channel", ""),
                    }
                    break
            if "ordinal_match" not in refs:
                m_about = re.search(r"(?:the one about|about|titled|called)\s+([A-Za-z0-9_+ .-]{2,40})", low)
                if m_about:
                    needle = m_about.group(1).strip()
                    hits = [it for it in pool if needle in (it.get("title", "") + " " + it.get("channel", "")).lower()]
                    if len(hits) == 1:
                        refs["topic_item_match"] = hits[0]
                    elif len(hits) > 1:
                        refs["ambiguous_item_matches"] = hits[:4]
        if "ordinal_match" not in refs and self.opened_items:
            if re.search(r"\b(opened before|previous video|previous one)\b", low):
                refs["opened_match"] = self.opened_items[-2] if len(self.opened_items) >= 2 else self.opened_items[-1]
            elif re.search(r"\b(last one i opened|last opened|that video)\b", low):
                refs["opened_match"] = self.opened_items[-1]

        return refs

    def _compact_turns(self) -> None:
        if len(self.turns) <= self.max_recent_turns:
            return
        overflow = self.turns[:-self.max_recent_turns]
        self.turns = self.turns[-self.max_recent_turns :]
        snippets = [f"{t.role}:{t.text[:55]}" for t in overflow]
        combined = f"{self.older_summary} | {' | '.join(snippets)}".strip(" |")
        # Cap compressed summary at ~220 chars so recent context always fits budget
        if len(combined) > 220:
            combined = "..." + combined[-217:]
        self.older_summary = combined

    def build_context_packet(
        self,
        goal: str,
        interactive_marks: list[Any] | None = None,
        relevant_memories: list[str] | None = None,
    ) -> dict[str, Any]:
        """Builds a compact, token-budgeted context dict ready for LLMPlanner & ScopeResolver."""
        search_inputs: list[dict[str, str]] = []
        other_controls: list[dict[str, str]] = []
        for m in (interactive_marks or [])[:35]:
            role = str(getattr(m, "role", "") or "").lower()
            name = str(getattr(m, "name", "") or "")
            ref = str(getattr(m, "ref", "") or "")
            item = {"mark_id": str(getattr(m, "mark_id", "")), "ref": ref, "role": role, "name": name[:50]}
            if role in ("searchbox", "textbox", "combobox") or "search" in name.lower():
                search_inputs.append(item)
            else:
                other_controls.append(item)

        recent_turns = [{"role": t.role, "source": t.source, "text": t.text[:120]} for t in self.turns[-self.max_recent_turns :]]
        recent_actions = [a.model_dump() for a in self.actions[-self.max_recent_actions :]]
        tabs_list = [t.model_dump() for t in self.open_tabs[:8]]
        results_pool = (self.current_results_list or self.last_results_list)[:8]
        packet: dict[str, Any] = {
            "goal": goal,
            "subgoal": self.current_subgoal,
            "active_tab": self.active_tab.model_dump(),
            "last_acted_tab_index": self.last_acted_tab_index,
            "open_tabs": tabs_list,
            "search_inputs": search_inputs[:8],
            "result_items": results_pool,
            "interactive_elements": other_controls[:14],
            "recent_turns": recent_turns,
            "recent_actions": recent_actions,
            "older_summary": self.older_summary,
            "pending_clarification": self.pending_clarification,
            "resolved_references": self.resolve_references(goal),
            "relevant_memories": list(relevant_memories or [])[:5],
        }

        # Enforce token budget strictly by trimming oldest history/controls first
        import json

        char_budget = self.token_budget * 4
        while len(json.dumps(packet, default=str)) > char_budget:
            if len(packet["interactive_elements"]) > 4:
                packet["interactive_elements"] = packet["interactive_elements"][:-2]
            elif len(packet["recent_actions"]) > 2:
                packet["recent_actions"] = packet["recent_actions"][1:]
            elif len(packet["recent_turns"]) > 2:
                packet["recent_turns"] = packet["recent_turns"][1:]
            elif packet["older_summary"]:
                packet["older_summary"] = ""
            elif len(packet["relevant_memories"]) > 1:
                packet["relevant_memories"] = packet["relevant_memories"][:-1]
            else:
                break
        return packet

    def format_prompt_block(
        self,
        goal: str,
        interactive_marks: list[Any] | None = None,
        relevant_memories: list[str] | None = None,
    ) -> str:
        """Formats the budgeted ContextManager packet as a terse, high-signal LLM prompt block."""
        pkt = self.build_context_packet(
            goal=goal,
            interactive_marks=interactive_marks,
            relevant_memories=relevant_memories,
        )
        lines: list[str] = [
            "=== SESSION CONTEXT ===",
            f"Active Tab [{pkt['active_tab']['tab_index']}]: title={pkt['active_tab']['title']!r} url={pkt['active_tab']['url'] or 'none'} (last_acted_tab={pkt['last_acted_tab_index']})",
        ]
        if pkt["open_tabs"]:
            tab_str = "; ".join(f"[{t['tab_index']}] {t['title']} ({t['domain'] or t['url']})" for t in pkt["open_tabs"])
            lines.append(f"Open Tabs: {tab_str}")
        if pkt["search_inputs"]:
            si = ", ".join(f"[{s['mark_id']}|ref={s['ref']}] {s['role']}:{s['name']!r}" for s in pkt["search_inputs"])
            lines.append(f"Search/Input Controls on Active Page: {si}")
        if pkt.get("result_items"):
            ri = "; ".join(
                f"#{it['index']}[ref={it.get('ref','') or '?'}] {it.get('title','')[:45]}"
                + (f" ({it['channel'][:20]})" if it.get("channel") else "")
                for it in pkt["result_items"]
            )
            lines.append(f"Result Items (ordered): {ri}")
        if pkt["recent_turns"]:
            ts = " | ".join(f"{t['role']}({t['source']}): {t['text']}" for t in pkt["recent_turns"])
            lines.append(f"Recent Turns: {ts}")
        if pkt["older_summary"]:
            lines.append(f"Earlier Summary: {pkt['older_summary']}")
        if pkt["recent_actions"]:
            acts = "; ".join(f"#{a['step']} {a['action']}({a['target']})->{a['result']} [tab {a['tab_index']}]" for a in pkt["recent_actions"])
            lines.append(f"Recent Actions: {acts}")
        if pkt["resolved_references"]:
            lines.append(f"Resolved References: {pkt['resolved_references']}")
        if pkt["pending_clarification"]:
            lines.append(f"Pending Clarification: {pkt['pending_clarification']}")
        if pkt["relevant_memories"]:
            lines.append("Relevant Long-Term Memories:")
            for mem in pkt["relevant_memories"]:
                lines.append(f"  - {mem}")
        text = "\n".join(lines)
        char_cap = self.token_budget * 4
        if len(text) > char_cap:
            text = text[: char_cap - 15] + "\n[truncated]"
        return text
