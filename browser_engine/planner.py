import json
import os
import re
import urllib.parse
import urllib.request
from typing import Any, Callable, Coroutine, Dict, List, Optional

from pydantic import BaseModel, Field

from browser_engine.adapter import BrowserAdapter
from browser_engine.auth_guard import detect_auth_on_snapshot
from browser_engine.llm_fallback import LLMFallbackPlanner
from browser_engine.models import A11ySnapshot, LLMFallbackConfig
from browser_engine.recovery import dismiss_overlays, execute_with_recovery


class BrowserPlanStep(BaseModel):
    """Single executable browser step emitted by BrowserStepPlanner."""

    step_index: int
    action: str  # open | snapshot | click | type | select | press | scroll | wait_for | download | extract_text | pause_for_auth
    description: str
    url: Optional[str] = None
    target: Optional[Any] = None
    value: Optional[str] = None
    key: Optional[str] = None
    stop_on_auth: bool = True


def _extract_prior_url(raw_goal: str) -> Optional[str]:
    m = re.search(
        r"(?<![@\w.])(https?://[^\s,()]+|www\.[^\s,()]+|[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.(?:com|org|io|net|edu|dev|gov|ai|app)(?:/[^\s,()]*)?)",
        raw_goal,
        re.I,
    )
    if not m:
        return None
    raw = m.group(1).rstrip(".,;!?)")
    return raw if raw.startswith("http") else f"https://{raw}"


def _parse_kv_fields(text: str) -> List[tuple[str, str]]:
    """Parses 'Field Name: Value' or 'Field Name=Value' pairs from a prompt."""
    pairs: List[tuple[str, str]] = []
    # Remove wrapper before parsing
    clean = _extract_latest_goal(text)
    clean = re.sub(r"https?://\S+", "", clean)
    for part in re.split(r"[,;\n]+", clean):
        part = re.sub(r"^\s*(?:open|go\s+to|navigate\s+to)\s+(?:and\s+)?", "", part, flags=re.I)
        part = re.sub(r"^\s*and\s+", "", part, flags=re.I)
        m = re.match(r"^\s*([A-Za-z][A-Za-z0-9 _/-]{1,40}?)\s*[:=]\s*(.+?)\s*$", part)
        if m:
            k = m.group(1).strip()
            v = m.group(2).strip().strip("'\"")
            if k.lower() not in ("http", "https", "follow-up instruction"):
                pairs.append((k, v))
    return pairs


def _extract_latest_goal(goal: str) -> str:
    """Strips prior-turn wrapper '(Follow-up instruction: ...)' if present."""
    m = re.search(r"Follow-up instruction:\s*(.+?)\)?$", goal.strip(), re.I)
    return m.group(1).strip() if m else goal.strip()


def _detect_initial_url(goal: str, full_raw_goal: str = "") -> str:
    url = _extract_prior_url(goal) or _extract_prior_url(full_raw_goal)
    if url:
        return url
    lower = goal.lower()
    if "youtube" in lower or "utube" in lower:
        return "https://www.youtube.com"
    if "github" in lower:
        return "https://github.com"
    if "render" in lower:
        return "https://dashboard.render.com"
    if "google" in lower:
        return "https://www.google.com"
    return "https://duckduckgo.com"


def _find_best_ref_for_target(snap: A11ySnapshot, hint: str) -> Optional[str]:
    """Finds the best ARIA [eN] ref matching a natural-language target hint."""
    if not hint:
        return None
    if hint in snap.refs:
        return hint
    tokens = [w for w in re.split(r"[^a-zA-Z0-9]+", hint.lower()) if len(w) >= 2]
    if not tokens:
        return None
    best_ref: Optional[str] = None
    best_score = 0
    for ref_id, er in snap.refs.items():
        hay = f"{er.role} {er.name}".lower()
        score = sum(1 for tok in tokens if tok in hay)
        if hint.lower() in (er.name or "").lower():
            score += 5
        if score > best_score:
            best_score = score
            best_ref = ref_id
    return best_ref if best_score > 0 else None


class BrowserStepPlanner:
    """
    Generates structured multi-step BrowserPlanStep sequences for arbitrary
    natural-language browser goals. Uses deterministic rules by default, or an
    optional configured LLM (Gemini / Ollama / OpenRouter / OpenAI) when enabled.
    """

    def __init__(
        self,
        llm_enabled: bool = False,
        provider: Optional[str] = None,
        model: Optional[str] = None,
    ) -> None:
        self.llm_enabled = llm_enabled
        self.provider = provider or self._auto_detect_provider()
        self.model = model

    @staticmethod
    def _auto_detect_provider() -> str:
        if os.getenv("GEMINI_API_KEY"):
            return "gemini"
        if os.getenv("OPENROUTER_API_KEY"):
            return "openrouter"
        if os.getenv("OPENAI_API_KEY"):
            return "openai"
        return "ollama"

    def generate_steps_deterministic(self, raw_goal: str) -> List[BrowserPlanStep]:
        goal = _extract_latest_goal(raw_goal)
        lower = goal.lower()
        url = _detect_initial_url(goal, full_raw_goal=raw_goal)
        steps: List[BrowserPlanStep] = [
            BrowserPlanStep(
                step_index=1,
                action="open",
                url=url,
                description=f"Open {url}",
            )
        ]
        idx = 2

        # Check explicit Field: Value / Field=Value pairs supplied by user
        kv_pairs = _parse_kv_fields(goal)
        if kv_pairs:
            for field_name, field_val in kv_pairs:
                if field_val.lower() in ("true", "yes", "checked", "check"):
                    steps.append(
                        BrowserPlanStep(
                            step_index=idx,
                            action="check",
                            target=field_name,
                            description=f"Check '{field_name}'",
                        )
                    )
                else:
                    steps.append(
                        BrowserPlanStep(
                            step_index=idx,
                            action="fill_auto",
                            target=field_name,
                            value=field_val,
                            description=f"Fill/Select '{field_name}' = '{field_val}'",
                        )
                    )
                idx += 1
            steps.append(
                BrowserPlanStep(
                    step_index=idx,
                    action="click",
                    target="Submit",
                    description="Submit the filled form",
                )
            )
            idx += 1
            steps.append(
                BrowserPlanStep(
                    step_index=idx,
                    action="extract_text",
                    description="Extract confirmation result",
                )
            )
            return steps

        # Split remaining clauses after "and" / "then" / ","
        clauses = [c.strip() for c in re.split(r"\b(?:then|and)\b|,", goal, flags=re.I) if c.strip()]
        for clause in clauses:
            cl = clause.lower()
            # Skip bare "open <url>" already handled in step 1
            if re.match(r"^(?:open|go to|navigate to|visit)\s+\S+$", cl):
                continue

            if any(w in cl for w in ["sign in", "signin", "log in", "login", "auth"]):
                steps.append(
                    BrowserPlanStep(
                        step_index=idx,
                        action="pause_for_auth",
                        description=f"Stop and ask user to sign in ({clause})",
                    )
                )
                idx += 1
                continue

            m_search = re.search(r"search(?:\s+for)?\s+['\"]?([^'\"]+)['\"]?", clause, re.I)
            if m_search:
                q = m_search.group(1).strip()
                q = re.sub(r"\s+(?:on|in)\s+(?:youtube|google|site).*$", "", q, flags=re.I).strip()
                if "youtube.com" in url and "search_query=" not in url and idx == 2:
                    steps[0].url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(q)}"
                    steps[0].description = f"Open YouTube search for '{q}'"
                else:
                    steps.append(
                        BrowserPlanStep(
                            step_index=idx,
                            action="type",
                            target="search",
                            value=q,
                            description=f"Search for '{q}'",
                        )
                    )
                    idx += 1
                    steps.append(
                        BrowserPlanStep(
                            step_index=idx,
                            action="press",
                            key="Enter",
                            description="Submit search query",
                        )
                    )
                    idx += 1
                continue

            m_choose = re.search(
                r"(?:choose|select|click|open)\s+(?:the\s+)?(?:project\s+)?['\"]?(.+?)['\"]?$",
                clause,
                re.I,
            )
            if m_choose and not cl.startswith(("open http", "open www")):
                tgt = re.sub(r"\b(?:till there is enough|for me)\b", "", m_choose.group(1), flags=re.I).strip()
                if tgt:
                    steps.append(
                        BrowserPlanStep(
                            step_index=idx,
                            action="click",
                            target=tgt,
                            description=f"Select / click '{tgt}'",
                        )
                    )
                    idx += 1
                    continue

            if ("fill" in cl or "submit" in cl or "register" in cl) and "form" in cl:
                steps.append(
                    BrowserPlanStep(
                        step_index=idx,
                        action="inspect_form_for_input",
                        description="Inspect form fields and ask user for required details",
                    )
                )
                idx += 1
                continue

            if "download" in cl:
                steps.append(
                    BrowserPlanStep(
                        step_index=idx,
                        action="download",
                        target="download",
                        description="Download target file",
                    )
                )
                idx += 1
                continue

            if any(w in cl for w in ["extract", "scrape", "read", "summarize"]):
                steps.append(
                    BrowserPlanStep(
                        step_index=idx,
                        action="extract_text",
                        description="Extract text content from active page",
                    )
                )
                idx += 1

        if len(steps) == 1:
            steps.append(
                BrowserPlanStep(
                    step_index=2,
                    action="snapshot",
                    description="Capture page accessibility snapshot & check auth state",
                )
            )
        return steps

    def _call_llm_for_steps(self, goal: str) -> Optional[List[BrowserPlanStep]]:
        prompt = (
            "You are a browser automation step planner. Convert the user's browser goal into a JSON array of steps.\n"
            "Allowed actions: open (needs url), snapshot, click (needs target label/text), type (needs target, value), "
            "select (needs target, value), press (needs key), scroll, wait_for (needs target), download (needs target), "
            "extract_text, pause_for_auth (use whenever sign-in/login/auth is needed so user takes over).\n"
            "Rule: Stop before any sign-in/login step with pause_for_auth, or rely on stop_on_auth=true.\n"
            f"User Goal: {goal}\n"
            'Respond ONLY with JSON array: [{"action":"open","url":"https://...","description":"..."}, ...]'
        )
        raw_text = ""
        if self.provider == "gemini":
            key = os.getenv("GEMINI_API_KEY", "")
            if not key:
                return None
            model = self.model or "gemini-2.5-flash"
            ep = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.0}}
            req = urllib.request.Request(
                ep, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST"
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
        elif self.provider == "ollama":
            model = self.model or "qwen2.5:7b"
            ep = os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/") + "/api/chat"
            body = {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False}
            req = urllib.request.Request(
                ep, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST"
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            raw_text = (data.get("message") or {}).get("content", "")
        else:
            api_key = os.getenv("OPENROUTER_API_KEY" if self.provider == "openrouter" else "OPENAI_API_KEY", "")
            if not api_key:
                return None
            base = "https://openrouter.ai/api/v1" if self.provider == "openrouter" else "https://api.openai.com/v1"
            model = self.model or ("openai/gpt-4o-mini" if self.provider == "openrouter" else "gpt-4o-mini")
            body = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.0}
            req = urllib.request.Request(
                f"{base}/chat/completions",
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            raw_text = data["choices"][0]["message"]["content"]

        txt = raw_text.strip()
        if "```" in txt:
            m = re.search(r"```(?:json)?\s*(.*?)```", txt, re.S)
            if m:
                txt = m.group(1).strip()
        items = json.loads(txt)
        if not isinstance(items, list) or not items:
            return None
        return [
            BrowserPlanStep(
                step_index=i + 1,
                action=str(it.get("action", "snapshot")),
                description=str(it.get("description") or it.get("action")),
                url=it.get("url"),
                target=it.get("target"),
                value=it.get("value"),
                key=it.get("key"),
                stop_on_auth=bool(it.get("stop_on_auth", True)),
            )
            for i, it in enumerate(items)
        ]

    def generate_steps(self, raw_goal: str) -> List[BrowserPlanStep]:
        goal = _extract_latest_goal(raw_goal)
        if self.llm_enabled:
            try:
                llm_steps = self._call_llm_for_steps(goal)
                if llm_steps:
                    return llm_steps
            except Exception:
                pass
        return self.generate_steps_deterministic(raw_goal)


async def run_browser_plan(
    adapter: BrowserAdapter,
    goal: str,
    steps: Optional[List[BrowserPlanStep]] = None,
    llm_fallback_config: Optional[LLMFallbackConfig] = None,
    on_step_frame: Optional[Callable[[int, int, BrowserPlanStep, Optional[str]], Coroutine[Any, Any, None]]] = None,
) -> Dict[str, Any]:
    """
    Executes multi-step browser automation with accessibility-tree ref resolution,
    overlay dismissal, optional LLM fallback, and automatic stop-on-auth handoff.
    """
    planner = BrowserStepPlanner(llm_enabled=bool(llm_fallback_config and llm_fallback_config.enabled))
    plan_steps = steps or planner.generate_steps(goal)
    llm_fb = LLMFallbackPlanner(llm_fallback_config) if (llm_fallback_config and llm_fallback_config.enabled) else None

    completed_steps: List[Dict[str, Any]] = []
    extracted_texts: List[str] = []
    total = len(plan_steps)

    for st in plan_steps:
        if st.action == "inspect_form_for_input":
            if adapter.page and not adapter.page.is_closed():
                await dismiss_overlays(adapter.page)
            snap = await adapter.snapshot()
            auth_reason = detect_auth_on_snapshot(snap)
            if auth_reason:
                return {
                    "ok": False,
                    "status": "AUTH_REQUIRED",
                    "message": auth_reason,
                    "url": snap.url,
                    "completed_steps": completed_steps,
                    "total_steps": total,
                }
            form_roles = {"textbox", "searchbox", "combobox", "checkbox", "radio", "spinbutton"}
            fields = [
                f"{er.name or er.role} ({er.role})"
                for er in snap.refs.values()
                if er.role in form_roles
            ]
            example_parts = [
                f"{(er.name or er.role)}: <value>"
                for er in snap.refs.values()
                if er.role in form_roles
            ][:4]
            msg = (
                f"Form details needed on {snap.url}. Detected fields: {', '.join(fields) or 'none'}. "
                f"Please reply with values (e.g., {', '.join(example_parts)}) so I can fill and submit it."
            )
            return {
                "ok": False,
                "status": "INPUT_REQUIRED",
                "message": msg,
                "fields": fields,
                "url": snap.url,
                "completed_steps": completed_steps,
                "total_steps": total,
            }

        if st.action == "pause_for_auth":
            cur_snap = await adapter.snapshot() if adapter.page else None
            msg = (
                f"Authentication / sign-in step reached ({st.description}). "
                "Automation stopped cleanly — please sign in via Live Browser ('Take over task') and resume."
            )
            return {
                "ok": False,
                "status": "AUTH_REQUIRED",
                "message": msg,
                "url": cur_snap.url if cur_snap else (st.url or ""),
                "completed_steps": completed_steps,
                "total_steps": total,
            }

        async def _exec_one():
            if st.action == "open":
                return await adapter.open(str(st.url))
            snap = await adapter.snapshot()
            resolved_target = st.target
            if isinstance(st.target, str):
                ref_hit = _find_best_ref_for_target(snap, st.target)
                if ref_hit:
                    resolved_target = ref_hit
                else:
                    resolved_target = {"text": st.target, "label": st.target, "css": st.target}

            if st.action == "snapshot":
                from browser_engine.models import BrowserStepResult
                return BrowserStepResult(
                    success=True,
                    action="snapshot",
                    url=snap.url,
                    title=snap.title,
                    data={"refs_count": len(snap.refs)},
                    strategy_used="aria_snapshot",
                )
            if st.action == "click":
                return await adapter.click(resolved_target)
            if st.action == "fill_auto":
                if isinstance(resolved_target, str) and resolved_target in snap.refs:
                    role = snap.refs[resolved_target].role
                    if role == "combobox":
                        sel_res = await adapter.select(resolved_target, label=st.value, timeout_ms=2500)
                        if not sel_res.success and st.value:
                            sel_res = await adapter.select(resolved_target, value=st.value, timeout_ms=2500)
                        return sel_res
                    if role == "checkbox":
                        return await adapter.click(resolved_target)
                return await adapter.type(resolved_target, str(st.value or ""))
            if st.action == "check":
                return await adapter.click(resolved_target)
            if st.action == "type":
                return await adapter.type(resolved_target, str(st.value or ""))
            if st.action == "select":
                sel_res = await adapter.select(resolved_target, label=st.value, timeout_ms=2500)
                if not sel_res.success and st.value:
                    sel_res = await adapter.select(resolved_target, value=st.value, timeout_ms=2500)
                return sel_res
            if st.action == "press":
                return await adapter.press(str(st.key or "Enter"))
            if st.action == "scroll":
                return await adapter.scroll()
            if st.action == "wait_for":
                return await adapter.wait_for(text=str(st.target) if st.target else None)
            if st.action == "download":
                return await adapter.download(resolved_target)
            if st.action == "extract_text":
                return await adapter.extract_text()
            return await adapter.snapshot()

        res = await execute_with_recovery(
            adapter,
            _exec_one,
            target=st.target,
            goal=f"{goal} | current step: {st.description}",
            llm_fallback=llm_fb,
            llm_config=llm_fallback_config,
            max_retries=2,
        )

        if adapter.page and not adapter.page.is_closed():
            await dismiss_overlays(adapter.page)
            post_snap = await adapter.snapshot()
            if on_step_frame:
                await on_step_frame(st.step_index, total, st, None)

            if st.stop_on_auth:
                auth_reason = detect_auth_on_snapshot(post_snap)
                if auth_reason:
                    completed_steps.append(
                        {"step": st.step_index, "action": st.action, "ok": True, "url": post_snap.url}
                    )
                    return {
                        "ok": False,
                        "status": "AUTH_REQUIRED",
                        "message": auth_reason,
                        "url": post_snap.url,
                        "completed_steps": completed_steps,
                        "total_steps": total,
                    }

        if not res.success:
            return {
                "ok": False,
                "status": "FAILED",
                "message": res.error or f"Step {st.step_index} ({st.description}) failed",
                "url": res.url,
                "completed_steps": completed_steps,
                "total_steps": total,
            }

        if st.action == "extract_text" and res.data.get("text"):
            extracted_texts.append(res.data["text"])

        completed_steps.append(
            {
                "step": st.step_index,
                "action": st.action,
                "description": st.description,
                "ok": True,
                "strategy": res.strategy_used,
                "url": res.url,
            }
        )

    final_url = adapter.page.url if adapter.page else ""
    final_title = (await adapter.page.title()) if adapter.page and not adapter.page.is_closed() else ""
    return {
        "ok": True,
        "status": "COMPLETED",
        "message": f"Completed all {len(completed_steps)} browser steps on {final_url}.",
        "url": final_url,
        "title": final_title,
        "completed_steps": completed_steps,
        "total_steps": total,
        "extracted_text": "\n".join(extracted_texts)[:2000] if extracted_texts else "",
    }
