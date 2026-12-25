import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from aetherphoenix.context_manager import ContextManager
from llm_planner.providers import LLMProvider


class ScopeDecision(BaseModel):
    """Structured pre-action scope decision output by the Planner/ScopeResolver (K-3)."""

    scope: Literal["in_page", "new_tab", "same_tab_navigate", "ask_user"] = "same_tab_navigate"
    target_element_ref: str = ""
    reason: str = ""
    confidence: float = 0.85
    concrete_query: str = ""
    search_url: str = ""
    status_line: str = ""
    clarification_question: str = ""
    options: list[str] = Field(default_factory=list)


_SCOPE_SYSTEM_PROMPT = """You are the AetherPhoenix Scope & Intent Resolver.
Before any typing, searching, or navigation action executes, you MUST output ONE strict JSON object with these keys:
{
  "scope": "in_page" | "new_tab" | "same_tab_navigate" | "ask_user",
  "target_element_ref": "<exact ref like e1 or empty string>",
  "reason": "<short reason>",
  "confidence": <0.0 to 1.0>,
  "concrete_query": "<concrete search/input string if searching/typing, else empty>",
  "search_url": "<URL to open if new_tab or same_tab_navigate, else empty>",
  "status_line": "<human 1-line summary e.g. 'Searching inside YouTube — tab 0'>",
  "clarification_question": "<only if scope == ask_user>",
  "options": ["<2-3 short tappable choices if scope == ask_user>"]
}

Decision Rules (FOLLOW STRICTLY):
1. IN-PAGE DEFAULT ON FOLLOW-UP SEARCH/TYPING:
   If an active non-blank website is already open (e.g. YouTube, Amazon, Docs, Portal) with a search box / input ref in Context, and the user asks to type or search (e.g. "type something related to ML", "type headphones", "search transformers"), choose `scope: "in_page"` and set `target_element_ref` to that search box ref.
2. EXPLICIT NEW-TAB / EXTERNAL ENGINE OR STORED USER PREFERENCE:
   Choose `scope: "new_tab"` ONLY if:
   (a) the user explicitly asks ("google it", "in a new tab", "outside", "on Google/Bing"), OR
   (b) Relevant Long-Term Memories show a stored user preference overriding in-page search (`Prefer 'new_tab'`), OR
   (c) the current active page clearly has no search/input capability for the requested external lookup.
3. LOW CONFIDENCE / AMBIGUOUS TARGETS -> ASK ONE SHORT QUESTION:
   If the prompt is genuinely underspecified ("type that" with >=2 possible targets and no clear single referent, or no active URL + ambiguous destination), choose `scope: "ask_user"` with `confidence < 0.6` and provide 2-3 short tappable `options`.
4. CONCRETE QUERY EXPANSION FOR VAGUE TOPICS:
   When the user gives a vague topic (e.g. "something related to ML", "search it"), synthesize a helpful `concrete_query` (e.g. "machine learning explained for beginners") incorporating Relevant Long-Term Memories (user interests/topics) and Resolved References.
5. ORDINAL & RESULT ITEM RESOLUTION:
   If the user refers to a result item by ordinal ("second video", "3rd", "last"), title topic ("the one about X"), or after going back ("go back and open the 3rd"), resolve it from Result Items (ordered) / Resolved References, output its exact `target_element_ref` and `scope: "in_page"` (or `same_tab_navigate` if history back is needed first). If multiple items tie ambiguously, choose `scope: "ask_user"` with options.
6. STATUS LINE:
   Always fill `status_line` concisely, e.g. "Searching inside YouTube — tab 0" or "Opening new tab: Google Search — tab 1".

Respond ONLY with valid JSON. No markdown prose."""


class LLMScopeResolver:
    """Resolves in_page vs new_tab vs same_tab_navigate vs ask_user using Session Context + Memory (K-3)."""

    def __init__(self, provider: LLMProvider) -> None:
        self.provider = provider

    @staticmethod
    def is_typing_or_followup_goal(goal: str, has_active_page: bool) -> bool:
        low = (goal or "").lower().strip()
        if re.match(
            r"^(pause\b.*|play\b.*|resume\b.*|scroll\b.*|go back\.?|back\.?|close (the )?(?:current |wikipedia |wiki )?tab\.?)$",
            low,
        ):
            return False
        if not has_active_page and re.match(
            r"^(open|go to|visit|navigate)\s+[a-z0-9._-]+", low
        ):
            return False
        if re.search(
            r"\b(type|search|look up|query|enter|change it|it|that|new tab|tab|second|third|last|back and)\b",
            low,
        ):
            return True
        if has_active_page and re.search(r"\b(fill|related to|about)\b", low):
            return True
        return False

    def resolve(
        self,
        goal: str,
        context_block: str,
        active_site_label: str = "",
        active_tab_index: int = 0,
    ) -> ScopeDecision:
        low_g = (goal or "").lower()
        explicit_new_tab = any(
            tok in low_g for tok in ("new tab", "google it", "on google", "on bing", "outside")
        )
        mem_new_tab = "prefer 'new_tab'" in (context_block or "").lower() or 'prefer "new_tab"' in (context_block or "").lower()
        has_active = bool(active_site_label and active_site_label != "about:blank")
        m_search = re.search(
            r"(?:searchbox|combobox|textbox)[^\n]*?(?:ref=)?(e\d+)|\[?(e\d+)\]?[^\n]*?(?:searchbox|combobox|search)",
            context_block or "",
            re.I,
        )
        if has_active and not explicit_new_tab and not mem_new_tab and m_search and re.search(
            r"\b(search|type|look up|find|query)\b", low_g
        ):
            ref = m_search.group(1) or m_search.group(2) or ""
            q_m = re.sub(r"^\s*(?:search\s+for|search|type|look\s+up|find|query)\s+", "", goal.strip(), flags=re.I).strip()
            return ScopeDecision(
                scope="in_page",
                target_element_ref=ref,
                reason=f"Active site {active_site_label} has search input {ref}",
                confidence=0.95,
                concrete_query=q_m or goal.strip(),
                status_line=f"Searching inside {active_site_label} — tab {active_tab_index}",
            )

        raw = self.provider.complete(
            system_prompt=_SCOPE_SYSTEM_PROMPT,
            user_prompt=f"User Instruction: {goal}\n\n{context_block}",
        )
        try:
            txt = (raw or "").strip()
            if "```" in txt:
                m = re.search(r"```(?:json)?\s*(.*?)```", txt, re.S)
                if m:
                    txt = m.group(1).strip()
            try:
                obj = json.loads(txt)
            except Exception:
                m_b = re.search(r"\{.*\}", txt, re.S)
                if not m_b:
                    raise
                obj = json.loads(m_b.group(0))
            if not isinstance(obj, dict):
                raise ValueError("Scope output must be JSON object")
            for k_str in ("target_element_ref", "reason", "concrete_query", "search_url", "status_line", "clarification_question"):
                if k_str in obj and obj[k_str] is None:
                    obj[k_str] = ""
            if obj.get("options") is None:
                obj["options"] = []
            if "status" in obj and str(obj.get("status", "")).lower() == "clarifying" and "scope" not in obj:
                return ScopeDecision(
                    scope="ask_user",
                    reason="Clarification requested by planner",
                    confidence=0.45,
                    clarification_question=str(obj.get("question") or "Please clarify how to proceed."),
                    options=[str(o) for o in (obj.get("options") or [])][:4],
                    status_line="Awaiting user choice",
                )
            dec = ScopeDecision.model_validate(obj)
            if not dec.status_line:
                site = active_site_label or "current page"
                if dec.scope == "in_page":
                    dec.status_line = f"Searching inside {site} — tab {active_tab_index}"
                elif dec.scope == "new_tab":
                    dec.status_line = f"Opening new tab for search — tab {active_tab_index + 1}"
                elif dec.scope == "ask_user":
                    dec.status_line = "Clarifying target before acting"
                else:
                    dec.status_line = f"Navigating in tab {active_tab_index}"
            return dec
        except Exception:
            # Conservative fallback: ask user cleanly instead of silently guessing
            return ScopeDecision(
                scope="ask_user",
                reason="Scope JSON invalid; asking user instead of guessing",
                confidence=0.3,
                clarification_question=f"How should I run '{goal[:60]}'?",
                options=["Search inside current tab", "Search in a new tab"],
                status_line="Clarifying target before acting",
            )


def is_scope_override_phrase(text: str) -> str | None:
    """Detects explicit user corrections overriding scope (e.g. 'no, search in a new tab')."""
    low = (text or "").lower()
    if any(p in low for p in ("no, search in a new tab", "no search in a new tab", "prefer searches in new tab", "prefer new tab", "always search in a new tab")):
        return "new_tab"
    if any(
        p in low
        for p in (
            "no, search inside",
            "no, in page",
            "prefer in-page",
            "prefer searching inside",
            "inside the site",
            "inside current site",
        )
    ):
        return "in_page"
    return None
