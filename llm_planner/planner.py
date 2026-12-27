import asyncio
import json
import re
import time
from typing import Any, Awaitable, Callable
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from shared.contracts.planner import PlanMetadata, PlannerOutput, PlannerResponse
from shared.contracts.task import Task, TaskCategory, TaskPriority, TaskType

from browser_engine.adapter import BrowserAdapter
from browser_engine.auth_guard import detect_auth_required
from browser_engine.models import PostCondition
from browser_engine.recovery import dismiss_overlays, execute_with_recovery
from browser_engine.verifier import verify_postconditions
from llm_planner.audit import ActionAuditLogger
from llm_planner.execution_controller import ExecutionController
from llm_planner.providers import LLMProvider
from llm_planner.safety import (
    SafetyDecision,
    check_pre_action_policy,
    evaluate_task_safety,
    require_user_confirmation,
)
from llm_planner.tool_catalog import ToolDescriptor, build_tool_catalog
from vision.live_overlay import (
    animate_scroll_indicator,
    clear_som_marks,
    find_mark_bbox,
    move_agent_cursor,
    render_live_som_boxes,
)
from vision.som import PerceptionSnapshot, perceive_page


class PlanSchemaValidationError(ValueError):
    """Raised when LLM planner output repeatedly fails JSON/contract validation."""


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    txt = (raw_text or "").strip()
    if "```" in txt:
        m = re.search(r"```(?:json)?\s*(.*?)```", txt, re.S)
        if m:
            txt = m.group(1).strip()
    try:
        obj = json.loads(txt)
    except Exception:
        m_brace = re.search(r"\{.*\}", txt, re.S)
        if not m_brace:
            raise
        obj = json.loads(m_brace.group(0))
    if isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj):
        return {"workflow_spec": "Execute planned steps", "tasks": obj}
    if not isinstance(obj, dict):
        raise ValueError("Planner output must be a top-level JSON object.")
    return obj


def _coerce_uuid(raw_id: Any, id_map: dict[str, UUID]) -> UUID:
    s = str(raw_id or "").strip()
    if s in id_map:
        return id_map[s]
    try:
        u = UUID(s)
        id_map[s] = u
        return u
    except Exception:
        u = uuid4()
        if s:
            id_map[s] = u
        return u


def _validate_and_build_planner_output(
    raw_obj: dict[str, Any],
    workflow_id: UUID,
    session_id: str,
    model_name: str,
    allowed_tools: set[str],
    execution_mode: str = "ASSISTED",
) -> PlannerOutput:
    """
    Validates raw LLM JSON against required PlannerOutput JSON Schema fields,
    normalizes alias task IDs to UUIDs, checks tool registry membership,
    and runs strict `PlannerOutput.model_validate` (acyclic DAG + LEAF/PHASE rules).
    """
    schema = PlannerOutput.model_json_schema()
    required_top = set(schema.get("required", []))
    if "workflow_spec" not in raw_obj and isinstance(raw_obj.get("tasks"), list) and len(raw_obj["tasks"]) > 0:
        raw_obj = {**raw_obj, "workflow_spec": str(raw_obj.get("execution_summary") or "Execute planned steps")}
    # workflow_spec and tasks must be present explicitly
    missing = [k for k in required_top if k not in raw_obj and k != "metadata"]
    if missing:
        raise ValueError(f"Missing required PlannerOutput schema fields: {missing}")

    if not isinstance(raw_obj.get("tasks"), list) or len(raw_obj["tasks"]) == 0:
        raise ValueError("'tasks' must be a non-empty list of Task objects.")

    id_map: dict[str, UUID] = {}
    raw_tasks = raw_obj["tasks"]
    # First pass to register IDs cleanly
    for idx, rt in enumerate(raw_tasks):
        if not isinstance(rt, dict):
            raise ValueError(f"Task at index {idx} must be a JSON object.")
        raw_tid = rt.get("task_id") or rt.get("id") or f"task_{idx+1}"
        _coerce_uuid(raw_tid, id_map)

    normalized_tasks: list[dict[str, Any]] = []
    dep_graph: dict[str, list[str]] = {}
    for idx, rt in enumerate(raw_tasks):
        raw_tid = rt.get("task_id") or rt.get("id") or f"task_{idx+1}"
        tid = _coerce_uuid(raw_tid, id_map)
        deps = [_coerce_uuid(d, id_map) for d in (rt.get("dependencies") or [])]
        ttype = str(rt.get("task_type") or "LEAF").upper()
        req_tool = str(rt.get("required_tool") or "")
        if ttype == "LEAF":
            if not req_tool:
                raise ValueError(f"LEAF task '{rt.get('task_name', idx)}' missing required_tool.")
            if allowed_tools and req_tool not in allowed_tools:
                raise ValueError(
                    f"Unknown tool '{req_tool}' in task '{rt.get('task_name', idx)}'. "
                    f"Allowed tools: {sorted(allowed_tools)}"
                )

        cat = str(rt.get("category") or "BROWSER").upper().split("|")[0].strip()
        if cat not in {c.value for c in TaskCategory}:
            raise ValueError(f"Invalid TaskCategory '{cat}'.")
        prio = str(rt.get("priority") or "MEDIUM").upper()
        if prio not in {p.value for p in TaskPriority}:
            prio = "MEDIUM"

        inp = dict(rt.get("inputs") or {})
        act_l = str(inp.get("action") or "").lower()
        val_s = str(inp.get("value") or inp.get("text") or "").strip()
        tgt_s = str(inp.get("target") or "").strip()
        if act_l == "type" and (
            val_s.startswith(("http://", "https://")) or tgt_s.lower().startswith("navigate to")
        ):
            inp["action"] = "navigate"
            if val_s.startswith(("http://", "https://")):
                inp["url"] = val_s
            elif tgt_s.lower().startswith("navigate to"):
                dom_g = tgt_s[11:].strip()
                inp["url"] = dom_g if dom_g.startswith("http") else f"https://{dom_g}"

        dep_graph[str(tid)] = [str(d) for d in deps]
        normalized_tasks.append(
            {
                "task_id": str(tid),
                "parent_task_id": str(_coerce_uuid(rt["parent_task_id"], id_map))
                if rt.get("parent_task_id")
                else None,
                "workflow_id": str(workflow_id),
                "task_name": str(rt.get("task_name") or f"Step {idx+1}"),
                "description": str(rt.get("description") or rt.get("task_name") or f"Step {idx+1}"),
                "task_type": ttype,
                "assigned_agent": str(rt.get("assigned_agent") or "WorkerAgent"),
                "required_tool": req_tool,
                "category": cat,
                "priority": prio,
                "dependencies": [str(d) for d in deps],
                "risk_level": str(rt.get("risk_level") or "MEDIUM").upper(),
                "permissions": list(rt.get("permissions") or []),
                "expected_output": str(rt.get("expected_output") or "Step verified cleanly"),
                "success_criteria": list(rt.get("success_criteria") or ["Postcondition verified"]),
                "failure_criteria": list(rt.get("failure_criteria") or ["Postcondition failed"]),
                "inputs": inp,
            }
        )

    # Also allow explicit dependency_graph entries if LLM gave string aliases
    if isinstance(raw_obj.get("dependency_graph"), dict):
        for k, v in raw_obj["dependency_graph"].items():
            ku = str(_coerce_uuid(k, id_map))
            dep_graph[ku] = [str(_coerce_uuid(x, id_map)) for x in (v or [])]

    candidate = {
        "metadata": {
            "version": "1.0",
            "planner_model": model_name,
            "execution_mode": execution_mode,
            "session_id": session_id,
        },
        "workflow_spec": str(raw_obj["workflow_spec"]),
        "tasks": normalized_tasks,
        "dependency_graph": dep_graph,
        "estimated_time_seconds": int(raw_obj.get("estimated_time_seconds") or len(normalized_tasks) * 15),
        "risks": list(raw_obj.get("risks") or []),
        "required_permissions": list(raw_obj.get("required_permissions") or ["BROWSER_ACCESS"]),
        "expected_outputs": list(raw_obj.get("expected_outputs") or []),
        "confidence_score": float(raw_obj.get("confidence_score") or 0.9),
        "execution_summary": str(raw_obj.get("execution_summary") or raw_obj["workflow_spec"]),
        "parallel_groups": [],
    }
    return PlannerOutput.model_validate(candidate)


def _call_provider_complete(
    provider: LLMProvider,
    system_prompt: str,
    user_prompt: str,
    image_path: str | None = None,
    use_fast: bool = False,
    response_schema: dict[str, Any] | None = None,
) -> str:
    """Invokes `provider.complete`, forwarding `use_fast` and `response_schema` when supported."""
    try:
        return provider.complete(
            system_prompt,
            user_prompt,
            image_path=image_path,
            use_fast=use_fast,
            response_schema=response_schema,
        )
    except TypeError:
        try:
            return provider.complete(system_prompt, user_prompt, image_path=image_path, use_fast=use_fast)
        except TypeError:
            return provider.complete(system_prompt, user_prompt, image_path=image_path)


class LLMPlanner:
    """
    Fix 1 LLM-driven Planner producing validated AetherPhoenix `PlannerOutput`
    contracts (or clarification questions) from user goals, tool registry schemas,
    and live A11y + Set-of-Marks browser context.
    """

    def __init__(
        self,
        provider: LLMProvider,
        tool_catalog: list[ToolDescriptor] | None = None,
        max_schema_retries: int = 3,
    ) -> None:
        self.provider = provider
        self.tool_catalog = tool_catalog if tool_catalog is not None else build_tool_catalog()
        self.max_schema_retries = max_schema_retries

    def _build_system_prompt(self) -> str:
        compact_tools = [
            {
                "name": t.name,
                "risk": t.risk_level,
                "actions": t.input_schema.get("properties", {}).get("action", {}).get("enum", []),
            }
            for t in self.tool_catalog
        ]
        tools_json = json.dumps(compact_tools)
        return (
            "You are AetherPhoenix LLMPlanner. Output EITHER:\n"
            '1) {"status":"clarifying","question":"...","options":["opt1","opt2"]}\n'
            "2) OR JSON plan:\n"
            '{"workflow_spec":"...","tasks":[{"task_id":"s1","task_name":"...","description":"...",'
            '"task_type":"LEAF","required_tool":"browser_automation","category":"BROWSER",'
            '"priority":"MEDIUM","dependencies":[],"risk_level":"LOW|MEDIUM|HIGH",'
            '"inputs":{"action":"...","url":"...","target":"e4","value":"..."}}]}\n'
            "Examples:\n"
            '1) "Open YouTube" -> {"workflow_spec":"Open YouTube","tasks":[{"task_id":"s1","task_name":"Open YouTube","required_tool":"browser_automation","category":"BROWSER","inputs":{"action":"open","url":"https://www.youtube.com"}}]}\n'
            '2) "Search monitors" (searchbox e4) -> {"workflow_spec":"Search monitors","tasks":[{"task_id":"s1","task_name":"Type monitors","required_tool":"browser_automation","category":"BROWSER","inputs":{"action":"type","target":"e4","value":"monitors"}},{"task_id":"s2","task_name":"Submit","required_tool":"browser_automation","category":"BROWSER","inputs":{"action":"press","key":"Enter"}}]}\n'
            '3) "Scroll down" -> {"workflow_spec":"Scroll down","tasks":[{"task_id":"s1","task_name":"Scroll down","required_tool":"browser_automation","category":"BROWSER","inputs":{"action":"scroll","direction":"down"}}]}\n'
            f"Tools: {tools_json}\n"
            "Respond ONLY with valid JSON. No markdown prose outside JSON."
        )

    def _build_context_block(
        self,
        context: dict[str, Any] | None = None,
        perception: PerceptionSnapshot | None = None,
        observation: str = "",
    ) -> str:
        parts: list[str] = []
        if context:
            if context.get("session_context_block"):
                parts.append(str(context["session_context_block"]))
            if context.get("scope_decision"):
                parts.append(f"Resolved Scope Decision: {json.dumps(context['scope_decision'], default=str)}")
            extra_ctx = {k: v for k, v in context.items() if k not in ("session_context_block", "scope_decision")}
            if extra_ctx:
                parts.append(f"Context: {json.dumps(extra_ctx, default=str)}")
        if perception and not (context and context.get("session_context_block")):
            marks_txt = "\n".join(
                f"[{m.mark_id}] ref={m.ref} role={m.role} name={m.name!r}"
                for m in perception.marks[:12]
            )
            parts.append(
                f"Live Browser URL: {perception.url}\n"
                f"Live Browser Title: {perception.title}\n"
                f"Needs Vision Fallback: {perception.needs_vision_fallback}\n"
                f"Interactive Elements (A11y refs & SoM marks):\n{marks_txt}\n"
                f"Accessibility Tree:\n{perception.a11y_tree[:450]}"
            )
            if perception.vision_analysis:
                parts.append(f"Vision Analysis:\n{perception.vision_analysis}")
        elif perception and perception.marks:
            marks_txt = "\n".join(
                f"[{m.mark_id}] ref={m.ref} role={m.role} name={m.name!r}"
                for m in perception.marks[:12]
            )
            parts.append(f"Active Page Interactive Elements:\n{marks_txt}")
        if observation:
            parts.append(f"Observed Last Step Result / Error:\n{observation}")
        return "\n\n".join(parts)

    def plan(
        self,
        goal: str,
        session_id: str | None = None,
        workflow_id: UUID | None = None,
        context: dict[str, Any] | None = None,
        perception: PerceptionSnapshot | None = None,
        observation: str = "",
        use_fast: bool = False,
        extra_instruction: str = "",
    ) -> tuple[PlannerResponse, PlannerOutput | None]:
        sid = session_id or str(uuid4())
        try:
            wf_id = workflow_id or UUID(sid)
        except Exception:
            wf_id = uuid4()

        allowed_tools = {t.name for t in self.tool_catalog}
        system_prompt = self._build_system_prompt()
        ctx_block = self._build_context_block(context=context, perception=perception, observation=observation)
        suffix = f"\n\n{extra_instruction}" if extra_instruction else ""
        user_prompt = f"User Goal: {goal}{suffix}\n\n{ctx_block}".strip()
        # Bug 5: skip screenshots when the DOM/a11y tree is sufficient
        image_path = (
            perception.som_screenshot_path
            if (perception and getattr(perception, "needs_vision_fallback", False))
            else None
        )

        allowed_refs = list(perception.refs.keys()) if (perception and perception.refs) else []
        target_schema: dict[str, Any] = (
            {"type": "string", "enum": allowed_refs + ["none"]} if allowed_refs else {"type": "string"}
        )
        plan_schema: dict[str, Any] = {
            "type": "object",
            "properties": {
                "status": {"type": "string"},
                "question": {"type": "string"},
                "options": {"type": "array", "items": {"type": "string"}},
                "workflow_spec": {"type": "string"},
                "tasks": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "task_id": {"type": "string"},
                            "task_name": {"type": "string"},
                            "description": {"type": "string"},
                            "task_type": {"type": "string"},
                            "required_tool": {"type": "string"},
                            "category": {"type": "string"},
                            "inputs": {
                                "type": "object",
                                "properties": {
                                    "action": {"type": "string"},
                                    "url": {"type": "string"},
                                    "target": target_schema,
                                    "value": {"type": "string"},
                                },
                                "required": ["action"],
                            },
                        },
                        "required": ["task_name", "required_tool", "inputs"],
                    },
                },
            },
        }

        last_err = ""
        for attempt in range(1, self.max_schema_retries + 1):
            attempt_prompt = user_prompt
            if last_err:
                attempt_prompt += (
                    f"\n\n[PREVIOUS OUTPUT INVALID - RETRY {attempt}/{self.max_schema_retries}]\n"
                    f"Validation Error: {last_err}\nFix the JSON to satisfy the schema exactly."
                )
            raw = _call_provider_complete(
                self.provider,
                system_prompt,
                attempt_prompt,
                image_path=image_path,
                use_fast=use_fast,
                response_schema=plan_schema,
            )
            try:
                obj = _extract_json_object(raw)
                if str(obj.get("status", "")).lower() == "clarifying" or (
                    "question" in obj and "tasks" not in obj
                ):
                    q = str(obj.get("question") or "Could you clarify your goal?")
                    opts = [str(o) for o in (obj.get("options") or [])]
                    return (
                        PlannerResponse(
                            session_id=sid,
                            status="clarifying",
                            reply=q,
                            action="await_user_input",
                            options=opts or None,
                        ),
                        None,
                    )

                # Item 1: validate that any [ev]N ref actually exists in perception.refs
                if perception is not None:
                    for rt in obj.get("tasks") or []:
                        tgt = str(((rt.get("inputs") or {}).get("target")) or "").strip()
                        if re.match(r"^[ev]\d+$", tgt, re.I) and tgt not in perception.refs:
                            raise ValueError(
                                f"Hallucinated ref '{tgt}' not in current snapshot refs {allowed_refs[:15]}"
                            )

                plan = _validate_and_build_planner_output(
                    raw_obj=obj,
                    workflow_id=wf_id,
                    session_id=sid,
                    model_name=getattr(self.provider, "model", "llm"),
                    allowed_tools=allowed_tools,
                )
                self.last_predicted_intent = str(obj.get("intent") or "")
                return (
                    PlannerResponse(
                        session_id=sid,
                        status="ready",
                        reply=plan.model_dump_json(),
                        action="execute_plan",
                    ),
                    plan,
                )
            except Exception as exc:
                last_err = str(exc)

        if "Hallucinated ref" in last_err:
            return (
                PlannerResponse(
                    session_id=sid,
                    status="clarifying",
                    reply="I could not match that element on the current page. Which item did you mean?",
                    action="await_user_input",
                    options=None,
                ),
                None,
            )

        raise PlanSchemaValidationError(
            f"LLMPlanner failed schema validation after {self.max_schema_retries} attempts: {last_err}"
        )

    def predict_next_actions(
        self,
        goal: str,
        session_id: str | None = None,
        workflow_id: UUID | None = None,
        context: dict[str, Any] | None = None,
        perception: PerceptionSnapshot | None = None,
    ) -> tuple[PlannerResponse, PlannerOutput | None]:
        """Brain-loop step (Bug 5): uses fast model to predict user intent + next 1-3 concrete actions (or 1 clarifying question)."""
        return self.plan(
            goal=goal,
            session_id=session_id,
            workflow_id=workflow_id,
            context=context,
            perception=perception,
            use_fast=True,
            extra_instruction=(
                "Predict user intent (optional 'intent' field) and output ONLY the next 1-3 likely concrete actions in tasks[]. "
                "If unsure or ambiguous, ask one short clarifying question with options."
            ),
        )

    def replan_after_step(
        self,
        goal: str,
        completed_tasks: list[str],
        observed_result: str,
        perception: PerceptionSnapshot | None = None,
        session_id: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> tuple[PlannerResponse, PlannerOutput | None]:
        obs = (
            f"Already completed steps: {completed_tasks}\n"
            f"Observation / Failure on current step: {observed_result}\n"
            "Produce ONLY the remaining tasks needed to finish the goal."
        )
        return self.plan(
            goal=goal,
            session_id=session_id,
            context=context,
            perception=perception,
            observation=obs,
            use_fast=False,
        )


class ClosedLoopRunResult(BaseModel):
    """Structured result from Supervisor-verified Fix 1 closed-loop execution."""

    ok: bool
    status: str  # COMPLETED | CLARIFYING | CONFIRMATION_REQUIRED | BLOCKED_DOMAIN | FAILED | STOPPED
    plan: PlannerOutput | None = None
    clarification: PlannerResponse | None = None
    scope_decision: dict[str, Any] | None = None
    completed_steps: list[dict[str, Any]] = Field(default_factory=list)
    action_log: list[dict[str, Any]] = Field(default_factory=list)
    safety_blocked_task: str | None = None
    replan_count: int = 0
    stop_halt_ms: float | None = None
    context_memory_ms: float | None = None
    extracted_text: str = ""
    url: str = ""
    error: str | None = None
    duration_s: float = 0.0


class LLMSupervisedRunner:
    """
    Executes goals under Fix 1 architecture:
      Input -> LLMPlanner (with live SoM + A11y perception) -> Worker (Playwright / tools)
      -> Safety gate (irreversible actions) -> Supervisor (concrete post-conditions)
      -> Healing (retry -> re-snapshot -> alt locator -> LLM replan).
    """

    def __init__(
        self,
        planner: LLMPlanner,
        adapter: BrowserAdapter | None = None,
        confirm_fn: Callable[[Task, SafetyDecision], bool] | None = None,
        async_confirm_fn: Callable[[Task, SafetyDecision], Awaitable[bool]] | None = None,
        max_replans: int = 2,
        controller: ExecutionController | None = None,
        visible_overlay: bool = True,
        cursor_wait_ms: int = 80,
        allowed_domains: list[str] | None = None,
        audit_logger: ActionAuditLogger | None = None,
        context_manager: Any = None,
        memory_store: Any = None,
        scope_resolver: Any = None,
    ) -> None:
        self.planner = planner
        self.adapter = adapter
        self.confirm_fn = confirm_fn
        self.async_confirm_fn = async_confirm_fn
        self.max_replans = max_replans
        self.controller = controller or ExecutionController()
        self.visible_overlay = visible_overlay
        self.cursor_wait_ms = cursor_wait_ms
        if allowed_domains is not None:
            self.allowed_domains = allowed_domains
        else:
            import os

            raw_allow = os.getenv("AETHER_ALLOWED_DOMAINS", "").strip()
            self.allowed_domains = [d.strip() for d in raw_allow.split(",") if d.strip()] if raw_allow else None
        self.audit_logger = audit_logger or ActionAuditLogger()
        self.context_manager = context_manager
        self.memory_store = memory_store
        self.scope_resolver = scope_resolver
        self._snapshot_cache: dict[tuple[str, str], PerceptionSnapshot] = {}

    async def _observe_cached(
        self,
        adapter: BrowserAdapter,
        som_dir: str | None,
        goal: str,
        force_refresh: bool = False,
    ) -> PerceptionSnapshot | None:
        if not (adapter.page and not adapter.page.is_closed()):
            return None
        cur_url = adapter.page.url or ""
        if not cur_url or cur_url == "about:blank":
            return None
        digest = ""
        try:
            digest = str(
                await adapter.page.evaluate(
                    "() => [document.title, document.body ? document.body.innerText.length : 0, "
                    "document.querySelectorAll('a,button,input,select,textarea,ytd-video-renderer').length].join('|')"
                )
            )
        except Exception:
            digest = ""
        key = (cur_url, digest)
        if not force_refresh and digest and key in self._snapshot_cache:
            return self._snapshot_cache[key]
        snap = await perceive_page(adapter.page, output_dir=som_dir, llm_provider=None, goal=goal)
        if digest:
            if len(self._snapshot_cache) >= 8:
                self._snapshot_cache.pop(next(iter(self._snapshot_cache)))
            self._snapshot_cache[key] = snap
        return snap

    def _mark_to_target(self, snap: PerceptionSnapshot, m: Any, fallback: Any) -> Any:
        if m.ref in snap.refs:
            return m.ref
        if m.css_fallback:
            return m.css_fallback
        if m.name:
            role = "link" if m.role == "a" else m.role
            if role in ("button", "link", "textbox", "searchbox", "combobox", "checkbox"):
                return {"role": role, "name": m.name, "text": m.name}
            return {"text": m.name, "label": m.name}
        return fallback

    def _resolve_target(self, snap: PerceptionSnapshot | None, inputs: dict[str, Any]) -> Any:
        mark_id = inputs.get("mark_id")
        target = inputs.get("target") or inputs.get("selector")
        if snap and mark_id is not None:
            for m in snap.marks:
                if m.mark_id == int(mark_id):
                    return self._mark_to_target(snap, m, target)
        if snap and isinstance(target, str):
            t_clean = target.strip()
            m_ref = re.match(r"^(?:exact\s+ref\s+|ref\s*=\s*|\[)?(e\d+|v\d+)\]?$", t_clean, re.I)
            if m_ref:
                t_clean = m_ref.group(1).lower()
                target = t_clean
            if t_clean in snap.refs:
                er = snap.refs[t_clean]
                if str(inputs.get("action") or "").lower() in ("type", "fill") and er.role in ("link", "button", "heading"):
                    for m in snap.marks:
                        if m.role in ("searchbox", "combobox", "textbox"):
                            return self._mark_to_target(snap, m, target)
                return t_clean
            tl = t_clean.lower()
            # Ordinal resolution directly from ordered result_items (Bug 3)
            if snap.result_items:
                for word, idx1 in (("first", 1), ("1st", 1), ("second", 2), ("2nd", 2), ("third", 3), ("3rd", 3), ("fourth", 4), ("4th", 4), ("fifth", 5), ("5th", 5), ("last", len(snap.result_items))):
                    if word in tl and 1 <= idx1 <= len(snap.result_items):
                        item = snap.result_items[idx1 - 1]
                        r_ref = item.get("ref")
                        if r_ref and r_ref in snap.refs:
                            return r_ref
                        r_href = str(item.get("href") or "")
                        if "/watch?v=" in r_href:
                            vid = r_href.split("/watch?v=")[1].split("&")[0]
                            return f'a[href*="{vid}"]'
                        r_title = str(item.get("title") or "")
                        if r_title:
                            return {"text": r_title[:45]}
            # Pass 1: exact name match
            for m in snap.marks:
                if m.name and m.name.lower() == tl:
                    return self._mark_to_target(snap, m, target)
            # Pass 2: substring / snake_case token match (e.g. 'search_input' -> Search combobox/searchbox)
            norm_tl = tl.replace("_", " ").strip()
            is_click_search = str(inputs.get("action") or "").lower() == "click" and "search" in norm_tl
            for m in snap.marks:
                mn = (m.name or "").lower()
                if is_click_search and any(bad in mn for bad in ("clear", "close", "dismiss")):
                    continue
                if mn and (norm_tl in mn or ("search" in norm_tl and ("search" in mn or m.role in ("searchbox", "combobox")))):
                    return self._mark_to_target(snap, m, target)
            if is_click_search:
                return 'button#search-icon-legacy, button[aria-label="Search"]'
            if "search" in norm_tl:
                for m in snap.marks:
                    if m.role in ("combobox", "searchbox", "textbox"):
                        return self._mark_to_target(snap, m, target)
        return target

    async def _run_leaf_browser_task(
        self,
        adapter: BrowserAdapter,
        task: Task,
        perception: PerceptionSnapshot | None,
    ) -> tuple[bool, str, str]:
        inputs = dict(task.inputs or {})
        action = str(inputs.get("action") or "open").lower()
        target = self._resolve_target(perception, inputs)
        if target is None and action in ("click", "type", "fill", "select"):
            desc_hint = f"{task.task_name} {task.description}".strip()
            if desc_hint:
                target = self._resolve_target(perception, {"target": desc_hint})

        async def _op():
            import os

            want_blank = "blank tab" in (task.description or task.task_name or "").lower()
            default_start = "about:blank" if want_blank else os.getenv("AETHER_NEW_TAB_URL", "https://www.google.com")
            if action == "new_tab" or (
                action in ("open", "navigate", "open_url")
                and str(inputs.get("url") or inputs.get("target") or "").strip().lower()
                in ("", "new_tab", "new tab", "tab")
            ):
                from browser_engine.models import BrowserStepResult

                if adapter._context is not None:
                    alive = [p for p in adapter._context.pages if not p.is_closed()]
                    blank_p = next((p for p in alive if (p.url or "") in ("", "about:blank")), None)
                    new_p = blank_p or await adapter._context.new_page()
                    adapter._pages = [p for p in adapter._context.pages if not p.is_closed()]
                    adapter._active_page = new_p
                    await new_p.bring_to_front()
                    raw_u = str(inputs.get("url") or "").strip()
                    target_u = raw_u if raw_u.startswith("http") else default_start
                    if target_u != "about:blank":
                        await new_p.goto(target_u, wait_until="domcontentloaded", timeout=adapter.default_timeout_ms)
                    return BrowserStepResult(
                        success=True,
                        action="new_tab",
                        url=new_p.url,
                        title=await new_p.title(),
                        strategy_used="context.new_page",
                    )
            if action in ("open", "navigate", "open_url"):
                return await adapter.open(str(inputs.get("url") or inputs.get("target") or ""))
            if action in ("go_back", "back"):
                await adapter.page.go_back(wait_until="domcontentloaded", timeout=adapter.default_timeout_ms)
                await adapter.snapshot()
                from browser_engine.models import BrowserStepResult

                return BrowserStepResult(
                    success=True,
                    action="go_back",
                    url=adapter.page.url,
                    title=await adapter.page.title(),
                    strategy_used="history_back",
                )
            if action == "close_tab":
                from browser_engine.models import BrowserStepResult

                if adapter._context is not None and len([p for p in adapter._context.pages if not p.is_closed()]) > 1:
                    closing = adapter.page
                    await closing.close()
                    alive = [p for p in adapter._context.pages if not p.is_closed()]
                    adapter._pages = alive
                    if alive:
                        adapter._active_page = alive[-1]
                        await adapter._active_page.bring_to_front()
                        await adapter.snapshot()
                    return BrowserStepResult(
                        success=True,
                        action="close_tab",
                        url=adapter.page.url if adapter.page else "",
                        title=await adapter.page.title() if adapter.page else "",
                        strategy_used="close_tab",
                    )
                return BrowserStepResult(
                    success=False,
                    action="close_tab",
                    url=adapter.page.url if adapter.page else "",
                    error="Cannot close the only open tab.",
                )
            if action == "click":
                return await adapter.click(target)
            if action in ("type", "fill"):
                return await adapter.type(
                    target,
                    str(inputs.get("value") or inputs.get("text") or ""),
                    delay_ms=18 if self.visible_overlay else 0,
                )
            if action == "select":
                return await adapter.select(target, label=inputs.get("value"), value=inputs.get("value"))
            if action == "press":
                return await adapter.press(str(inputs.get("key") or "Enter"), target=target)
            if action == "scroll":
                raw_dir = str(inputs.get("direction") or "down").lower()
                goal_l = (task.description or task.task_name or "").lower()
                amt = int(inputs.get("amount") or (240 if "a bit" in goal_l else 550))
                if "bottom" in goal_l or raw_dir == "bottom":
                    raw_dir = "bottom"
                elif "top" in goal_l or raw_dir == "top":
                    raw_dir = "top"
                scroll_tgt = (
                    target
                    if (
                        target
                        and target not in ("down", "up", "bottom", "top", "page", "window")
                        and not re.match(r"^[ev]\d+$", str(target).strip(), re.I)
                    )
                    else None
                )
                return await adapter.scroll(
                    direction=raw_dir,
                    amount=amt,
                    target=scroll_tgt,
                    until_text=inputs.get("until_text") or inputs.get("text"),
                )
            if action == "wait_for":
                return await adapter.wait_for(
                    selector=inputs.get("selector"),
                    text=inputs.get("text"),
                    url_contains=inputs.get("url_contains"),
                )
            if action == "switch_tab":
                url_pat = inputs.get("url_contains")
                if url_pat:
                    deadline = time.monotonic() + 2.0
                    while time.monotonic() < deadline:
                        if any(url_pat in (p.url or "") for p in getattr(adapter, "_pages", []) if not p.is_closed()):
                            break
                        await asyncio.sleep(0.1)
                sw_res = await adapter.switch_tab(
                    index=inputs.get("index"),
                    url_contains=url_pat,
                )
                if not sw_res.success and sw_res.error_code == "TAB_NOT_FOUND" and url_pat and adapter._context is not None:
                    # Heal: open a new tab and navigate to the resolved site URL instead of failing
                    await self.controller.emit({"type": "scope_decision", "status_line": f"Retrying: opening new tab for {url_pat}"})
                    site_u = url_pat if url_pat.startswith("http") else (f"https://www.{url_pat}" if "." in url_pat else f"https://www.{url_pat}.com")
                    alive = [p for p in adapter._context.pages if not p.is_closed()]
                    blank_p = next((p for p in alive if (p.url or "") in ("", "about:blank")), None)
                    new_p = blank_p or await adapter._context.new_page()
                    adapter._pages = [p for p in adapter._context.pages if not p.is_closed()]
                    adapter._active_page = new_p
                    await new_p.bring_to_front()
                    await new_p.goto(site_u, wait_until="domcontentloaded", timeout=adapter.default_timeout_ms)
                    from browser_engine.models import BrowserStepResult

                    return BrowserStepResult(
                        success=True,
                        action="new_tab",
                        url=new_p.url,
                        title=await new_p.title(),
                        strategy_used="heal_tab_not_found_new_tab",
                    )
                if sw_res.success and adapter.page and not adapter.page.is_closed():
                    try:
                        await adapter.page.wait_for_load_state("domcontentloaded", timeout=2000)
                    except Exception:
                        pass
                return sw_res
            if action == "download":
                return await adapter.download(
                    target,
                    timeout_ms=max(3000, int(getattr(adapter, "default_timeout_ms", 5000))),
                )
            if action == "extract_text":
                ext_target = inputs.get("target") or inputs.get("selector")
                return await adapter.extract_text(target=ext_target)
            snap = await adapter.snapshot()
            from browser_engine.models import BrowserStepResult

            return BrowserStepResult(success=True, action="snapshot", url=snap.url, title=snap.title)

        if self.visible_overlay and adapter.page and not adapter.page.is_closed():
            try:
                marks = perception.marks if perception else []
                chosen_mid, chosen_box = find_mark_bbox(
                    marks,
                    ref=target if isinstance(target, str) else None,
                    name_hint=str(inputs.get("target") or inputs.get("selector") or ""),
                )
                if marks:
                    c_label = str(inputs.get("choice_label") or task.task_name)[:28]
                    await render_live_som_boxes(
                        adapter.page, marks, chosen_mark_id=chosen_mid, chosen_label=c_label
                    )
                cx: float | None = None
                cy: float | None = None
                if chosen_box:
                    cx = chosen_box.x + chosen_box.width / 2.0
                    cy = chosen_box.y + chosen_box.height / 2.0
                elif target and action in ("click", "download", "type", "fill", "select"):
                    try:
                        from browser_engine.snapshot import build_candidate_locators

                        cands = build_candidate_locators(
                            adapter.page, target, snapshot=adapter._last_snapshot
                        )
                        for _s, loc in cands[:2]:
                            b = await loc.bounding_box(timeout=350)
                            if b:
                                cx = b["x"] + b["width"] / 2.0
                                cy = b["y"] + b["height"] / 2.0
                                break
                    except Exception:
                        pass
                if cx is not None and cy is not None:
                    await move_agent_cursor(
                        adapter.page,
                        cx,
                        cy,
                        label=f"#{chosen_mid or '?'} {task.task_name[:22]}",
                        trigger_ripple=action in ("click", "download", "type", "fill"),
                        wait_ms=max(320, self.cursor_wait_ms) if self.cursor_wait_ms >= 50 else self.cursor_wait_ms,
                    )
                elif action == "scroll":
                    await move_agent_cursor(
                        adapter.page,
                        640,
                        360,
                        label=f"scroll {str(inputs.get('direction') or 'down')}",
                        trigger_ripple=False,
                        wait_ms=80,
                    )
            except Exception:
                pass

        try:
            res = await execute_with_recovery(adapter, _op, target=target, goal=task.description, max_retries=2)
            if (
                res.success
                and self.visible_overlay
                and action in ("open", "go_back", "press", "switch_tab")
                and adapter.page
                and not adapter.page.is_closed()
            ):
                try:
                    await move_agent_cursor(
                        adapter.page,
                        640,
                        180,
                        label=f"#{action} {task.task_name[:20]}",
                        trigger_ripple=action == "press",
                        wait_ms=60,
                    )
                except Exception:
                    pass
        finally:
            if self.visible_overlay and adapter.page and not adapter.page.is_closed():
                try:
                    await clear_som_marks(adapter.page)
                except Exception:
                    pass
        if not res.success:
            return False, res.error or f"Step '{task.task_name}' failed", ""

        if res.success and action == "open" and res.action != "new_tab" and adapter.page and not adapter.page.is_closed():
            if not adapter.page.url or adapter.page.url == "about:blank":
                return False, "Supervisor post-condition failed: page remained at about:blank after open", ""

        # Supervisor post-condition verification (deterministic, never trust LLM claim alone)
        pc_raw = inputs.get("post_condition") or {}
        if isinstance(pc_raw, dict) and any(pc_raw.values()):
            pc = PostCondition(**{k: v for k, v in pc_raw.items() if k in PostCondition.model_fields})
            ok_pc, issues = await verify_postconditions(adapter, pc)
            if not ok_pc:
                return False, f"Supervisor post-condition failed: {'; '.join(issues)}", ""

        ext = ""
        if action == "extract_text":
            ext = str((res.data or {}).get("text") or "")
        return True, "", ext

    async def _collect_tab_state(self, adapter: BrowserAdapter) -> tuple[str, str, int, list[dict[str, Any]]]:
        cur_url = ""
        cur_title = ""
        cur_idx = 0
        open_tabs: list[dict[str, Any]] = []
        if adapter._context is not None:
            pages = [p for p in adapter._context.pages if not p.is_closed()]
            for i, p in enumerate(pages):
                try:
                    t = await p.title()
                except Exception:
                    t = ""
                open_tabs.append({"index": i, "title": t, "url": p.url})
            if adapter.page and adapter.page in pages:
                cur_idx = pages.index(adapter.page)
                cur_url = adapter.page.url or ""
                try:
                    cur_title = await adapter.page.title()
                except Exception:
                    cur_title = ""
        elif adapter.page and not adapter.page.is_closed():
            cur_url = adapter.page.url or ""
            try:
                cur_title = await adapter.page.title()
            except Exception:
                cur_title = ""
            open_tabs = [{"index": 0, "title": cur_title, "url": cur_url}]
        return cur_url, cur_title, cur_idx, open_tabs

    async def run(
        self,
        goal: str,
        som_dir: str | None = None,
        input_source: str = "text",
        _is_subgoal: bool = False,
    ) -> ClosedLoopRunResult:
        t0 = time.perf_counter()
        owns_adapter = self.adapter is None
        adapter = self.adapter or BrowserAdapter(headless=True)
        completed_steps: list[dict[str, Any]] = []
        extracted_chunks: list[str] = []
        replan_count = 0
        scope_dec_dict: dict[str, Any] | None = None
        context_memory_ms: float | None = None
        planner_ctx: dict[str, Any] | None = None
        pre_perception: PerceptionSnapshot | None = None

        self.controller.status = "thinking"
        await self.controller.emit({"type": "status", "status": "thinking", "goal": goal})

        try:
            if not _is_subgoal:
                from llm_planner.subgoals import decompose_goal, verify_subgoal_postcondition

                subgoals = decompose_goal(goal)
                if len(subgoals) > 1:
                    await self.controller.emit(
                        {"type": "subgoals", "items": [sg.model_dump() for sg in subgoals]}
                    )
                    last_res: ClosedLoopRunResult | None = None
                    for sg in subgoals:
                        sg.status = "running"
                        await self.controller.emit(
                            {"type": "subgoals", "items": [s.model_dump() for s in subgoals]}
                        )
                        _, _, _, prev_tabs = await self._collect_tab_state(adapter)
                        prev_tab_count = len(prev_tabs) if prev_tabs else 1
                        ok_sg = False
                        fail_reason = ""
                        for _attempt in range(3):
                            last_res = await self.run(
                                sg.text, som_dir=som_dir, input_source=input_source, _is_subgoal=True
                            )
                            if last_res.status in ("CLARIFYING", "CONFIRMATION_REQUIRED", "STOPPED", "BLOCKED_DOMAIN"):
                                return last_res
                            cur_url, cur_title, _, cur_tabs = await self._collect_tab_state(adapter)
                            cur_tab_count = len(cur_tabs) if cur_tabs else 1
                            if last_res.ok:
                                v_ok, v_reason = verify_subgoal_postcondition(
                                    sg,
                                    url=cur_url,
                                    title=cur_title,
                                    tab_count=cur_tab_count,
                                    prev_tab_count=prev_tab_count,
                                )
                                if v_ok:
                                    ok_sg = True
                                    break
                                fail_reason = v_reason
                            else:
                                fail_reason = last_res.error or f"Sub-goal '{sg.text}' failed"
                        if not ok_sg:
                            sg.status = "failed"
                            sg.error = fail_reason
                            await self.controller.emit(
                                {"type": "subgoals", "items": [s.model_dump() for s in subgoals]}
                            )
                            self.controller.status = "failed"
                            return ClosedLoopRunResult(
                                ok=False,
                                status="FAILED",
                                url=adapter.page.url if adapter.page and not adapter.page.is_closed() else "",
                                error=f"Sub-goal '{sg.text}' failed: {fail_reason}",
                                duration_s=time.perf_counter() - t0,
                            )
                        sg.status = "done"
                        await self.controller.emit(
                            {"type": "subgoals", "items": [s.model_dump() for s in subgoals]}
                        )
                    self.controller.status = "done"
                    return last_res or ClosedLoopRunResult(
                        ok=True,
                        status="COMPLETED",
                        url=adapter.page.url if adapter.page and not adapter.page.is_closed() else "",
                        duration_s=time.perf_counter() - t0,
                    )

            from browser_commands.commands import help_text, parse_browser_command, resolve_new_tab_url

            cmd_info = parse_browser_command(goal)
            cmd_name = cmd_info.get("command")
            if cmd_name == "help":
                self.controller.status = "done"
                return ClosedLoopRunResult(
                    ok=True,
                    status="COMPLETED",
                    extracted_text=help_text(),
                    duration_s=time.perf_counter() - t0,
                )
            if cmd_name == "new_tab":
                target_url = resolve_new_tab_url(goal)
                if adapter._context is None:
                    await adapter.start()
                new_p = await adapter._context.new_page()
                if hasattr(adapter, "_pages") and new_p not in adapter._pages:
                    adapter._pages.append(new_p)
                adapter._active_page = new_p
                await new_p.goto(target_url, wait_until="domcontentloaded", timeout=15000)
                self.controller.status = "done"
                return ClosedLoopRunResult(
                    ok=True,
                    status="COMPLETED",
                    url=new_p.url,
                    extracted_text=f"Opened new tab: {new_p.url}",
                    duration_s=time.perf_counter() - t0,
                )
            elif cmd_name in ("bookmarks", "history", "downloads") and cmd_info.get("url"):
                if adapter._context is None:
                    await adapter.start()
                new_p = await adapter._context.new_page()
                if hasattr(adapter, "_pages") and new_p not in adapter._pages:
                    adapter._pages.append(new_p)
                adapter._active_page = new_p
                await new_p.goto(cmd_info["url"], wait_until="domcontentloaded", timeout=15000)
                self.controller.status = "done"
                return ClosedLoopRunResult(
                    ok=True,
                    status="COMPLETED",
                    url=cmd_info["url"],
                    extracted_text=f"Opened {cmd_name}",
                    duration_s=time.perf_counter() - t0,
                )

            if self.memory_store is not None and re.search(
                r"\b(i\s+prefer|prefer\s+searching|always\s+search)\b", goal or "", re.I
            ):
                from aetherphoenix.scope_resolver import is_scope_override_phrase

                pref_scope = is_scope_override_phrase(goal) or (
                    "new_tab" if "new tab" in (goal or "").lower() else "in_page"
                )
                site_m = re.search(r"\bon\s+([A-Za-z0-9.-]+)", goal or "", re.I)
                pref_site = (site_m.group(1).lower() if site_m else "general").strip(".")
                if "youtube" in pref_site:
                    pref_site = "www.youtube.com"
                self.memory_store.record_scope_preference(pref_site, pref_scope, reason=goal)
                await self.controller.emit(
                    {"type": "scope_decision", "status_line": f"Saved preference: {pref_scope} on {pref_site}", "scope": pref_scope}
                )
                self.controller.status = "done"
                return ClosedLoopRunResult(
                    ok=True,
                    status="COMPLETED",
                    extracted_text=f"Saved preference '{pref_scope}' for {pref_site}.",
                    duration_s=time.perf_counter() - t0,
                )

            # Step 4 user control: "forget this ..." voice/text instruction removes matching memory
            from browser_commands.commands import help_text, parse_browser_command, resolve_new_tab_url

            cmd_info = parse_browser_command(goal)
            cmd_name = cmd_info.get("command")
            if cmd_name == "help":
                self.controller.status = "done"
                return ClosedLoopRunResult(
                    ok=True,
                    status="COMPLETED",
                    extracted_text=help_text(),
                    duration_s=time.perf_counter() - t0,
                )
            if cmd_name == "new_tab":
                target_url = resolve_new_tab_url(goal)
                if adapter._context is None:
                    await adapter.start()
                new_p = await adapter._context.new_page()
                if hasattr(adapter, "_pages") and new_p not in adapter._pages:
                    adapter._pages.append(new_p)
                adapter._active_page = new_p
                await new_p.goto(target_url, wait_until="domcontentloaded", timeout=15000)
                self.controller.status = "done"
                return ClosedLoopRunResult(
                    ok=True,
                    status="COMPLETED",
                    url=new_p.url,
                    extracted_text=f"Opened new tab: {new_p.url}",
                    duration_s=time.perf_counter() - t0,
                )
            elif cmd_name in ("bookmarks", "history", "downloads") and cmd_info.get("url"):
                if adapter._context is None:
                    await adapter.start()
                new_p = await adapter._context.new_page()
                if hasattr(adapter, "_pages") and new_p not in adapter._pages:
                    adapter._pages.append(new_p)
                adapter._active_page = new_p
                await new_p.goto(cmd_info["url"], wait_until="domcontentloaded", timeout=15000)
                self.controller.status = "done"
                return ClosedLoopRunResult(
                    ok=True,
                    status="COMPLETED",
                    url=cmd_info["url"],
                    extracted_text=f"Opened {cmd_name}",
                    duration_s=time.perf_counter() - t0,
                )

            if self.memory_store is not None and re.search(r"\bforget\s+(this|that|about)\b", goal or "", re.I):
                removed = self.memory_store.forget_matching(goal)
                await self.controller.emit(
                    {"type": "scope_decision", "status_line": f"Forgot {removed} matching memory item(s)", "scope": "memory_control"}
                )
                self.controller.status = "done"
                return ClosedLoopRunResult(
                    ok=True,
                    status="COMPLETED",
                    extracted_text=f"Removed {removed} memory entries matching '{goal}'.",
                    duration_s=time.perf_counter() - t0,
                )

            if self.context_manager is not None or self.memory_store is not None or self.scope_resolver is not None:
                from urllib.parse import urlparse
                from aetherphoenix.scope_resolver import LLMScopeResolver, is_scope_override_phrase

                cur_url, cur_title, cur_idx, open_tabs = await self._collect_tab_state(adapter)
                domain = (urlparse(cur_url).hostname or "").lower() if cur_url else ""

                # Item 2: Deterministic guard 1 — never call LLM on chrome-error:// or blank page for non-navigation goals
                is_nav_goal = bool(
                    re.search(r"^\s*(?:open|go to|visit|navigate)\b|https?://", goal or "", re.I)
                )
                if cur_url.startswith("chrome-error://") and not is_nav_goal:
                    err_txt = f"page failed to load: {cur_url}"
                    self.controller.status = "failed"
                    await self.controller.emit({"type": "status", "status": "failed", "error": err_txt, "goal": goal})
                    return ClosedLoopRunResult(
                        ok=False,
                        status="FAILED",
                        url=cur_url,
                        error=err_txt,
                        duration_s=time.perf_counter() - t0,
                    )

                # Item 2: Deterministic guard 2 — bare pronoun/ordinal without candidates -> clarify directly
                low_g = (goal or "").lower().strip()
                has_pronoun_or_ord = bool(
                    re.match(r"^(?:click|open|play|select)\s+(?:that|it|this|the\s+(?:second|2nd|third|3rd|fourth|4th|fifth|5th|last))\b", low_g)
                )
                if has_pronoun_or_ord and self.context_manager is not None:
                    refs_chk = self.context_manager.resolve_references(goal)
                    if not any(
                        refs_chk.get(k)
                        for k in ("ordinal_match", "topic_item_match", "it_ref", "opened_match")
                    ) and not (self.context_manager.current_results_list or self.context_manager.last_results_list):
                        from shared.contracts.planner import PlannerResponse as _PR

                        q = "Which item on the page did you mean?"
                        self.controller.status = "idle"
                        return ClosedLoopRunResult(
                            ok=False,
                            status="CLARIFYING",
                            clarification=_PR(
                                session_id=str(uuid4()),
                                status="clarifying",
                                reply=q,
                                action="await_user_input",
                                options=None,
                            ),
                            url=cur_url,
                            duration_s=time.perf_counter() - t0,
                        )

                if self.memory_store is not None:
                    override = is_scope_override_phrase(goal)
                    if override:
                        self.memory_store.record_scope_preference(domain or "general", override, reason=goal)
                        if self.context_manager is not None:
                            self.context_manager.clear_pending_clarification()

                if adapter.page and not adapter.page.is_closed() and cur_url and cur_url != "about:blank":
                    pre_perception = await self._observe_cached(adapter, som_dir, goal)

                # Measure strictly ContextManager + Memory retrieval overhead (< 300 ms budget)
                t_cm0 = time.perf_counter()
                relevant_mems: list[str] = []
                if self.memory_store is not None:
                    relevant_mems = self.memory_store.retrieve_relevant(goal, active_site=domain)

                ctx_block = ""
                if self.context_manager is not None:
                    self.context_manager.update_browser_state(
                        active_url=cur_url,
                        active_title=cur_title,
                        active_tab_index=cur_idx,
                        open_tabs=open_tabs,
                    )
                    if pre_perception is not None and pre_perception.result_items:
                        self.context_manager.update_result_items(pre_perception.result_items)
                    if self.visible_overlay and pre_perception is not None and pre_perception.marks and adapter.page and not adapter.page.is_closed():
                        try:
                            from vision.energy_highlight import render_energy_highlights

                            await render_live_som_boxes(adapter.page, pre_perception.marks)
                            energy_items = [
                                {"ref": m.ref, "label": m.name or m.role, "bbox": m.bbox.model_dump() if hasattr(m.bbox, "model_dump") else m.bbox}
                                for m in pre_perception.marks[:12]
                                if getattr(m, "bbox", None)
                            ]
                            if energy_items:
                                await render_energy_highlights(adapter.page, energy_items, state="candidate")
                        except Exception:
                            pass
                    # Deterministic title/channel/topic/ordinal click via card grouper + fuzzy resolver
                    if pre_perception is not None and re.search(
                        r"^\s*(?:click|open|play|select)\b",
                        goal or "",
                        re.I,
                    ) and not re.search(r"\b(?:new\s+tab|bookmarks|history|downloads)\b", goal or "", re.I):
                        try:
                            from aetherphoenix.item_grouper import filter_countable_items, group_page_items
                            from aetherphoenix.result_resolver import resolve_result_item

                            cards = await group_page_items(adapter.page)
                            countable, _ = filter_countable_items(cards)
                            if countable:
                                r_match = resolve_result_item(goal, countable)
                                if r_match.get("status") == "matched":
                                    chosen = r_match["item"]
                                    href = chosen.get("href") or ""
                                    target_url = (
                                        f"https://www.youtube.com{href}"
                                        if href.startswith("/") and "youtube.com" in (cur_url or "")
                                        else href
                                    )
                                    if target_url:
                                        if self.visible_overlay and chosen.get("bbox"):
                                            try:
                                                from vision.energy_highlight import render_energy_highlights

                                                await render_energy_highlights(
                                                    adapter.page,
                                                    [{"ref": chosen.get("ref", "card_1"), "label": chosen.get("title", ""), "bbox": chosen["bbox"]}],
                                                    state="chosen",
                                                )
                                            except Exception:
                                                pass
                                        await adapter.page.goto(target_url, wait_until="domcontentloaded", timeout=15000)
                                        self.controller.status = "done"
                                        return ClosedLoopRunResult(
                                            ok=True,
                                            status="COMPLETED",
                                            url=adapter.page.url,
                                            extracted_text=f"Opened: {chosen.get('title') or target_url}",
                                            duration_s=time.perf_counter() - t0,
                                        )
                        except Exception:
                            pass

                    # Deterministic ordinal/result-item click (prevents LLM hallucination on "click the second video")
                    if pre_perception is not None and pre_perception.result_items and re.search(
                        r"\b(?:click|open|play|select)\b.*\b(?:first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th|last)\b",
                        goal or "",
                        re.I,
                    ):
                        ord_refs = self.context_manager.resolve_references(goal)
                        ord_m = ord_refs.get("ordinal_match")
                        if ord_m and (ord_m.get("ref") or ord_m.get("url")):
                            chosen_ref = ord_m.get("ref")
                            if self.visible_overlay and adapter.page and not adapter.page.is_closed():
                                try:
                                    await render_live_som_boxes(adapter.page, pre_perception.marks, chosen_ref=chosen_ref)
                                except Exception:
                                    pass
                            target_val = chosen_ref or ord_m.get("url")
                            act_name = "click" if chosen_ref else "navigate"
                            res_ord = await adapter.execute(
                                {"action": act_name, "target": target_val, "url": ord_m.get("url")}
                            )
                            if res_ord.ok:
                                self.context_manager.record_opened_item(
                                    title=ord_m.get("title", ""),
                                    url=adapter.page.url if adapter.page and not adapter.page.is_closed() else (ord_m.get("url") or ""),
                                    ref=chosen_ref or "",
                                    tab_index=cur_idx,
                                )
                                self.controller.status = "done"
                                return ClosedLoopRunResult(
                                    ok=True,
                                    status="COMPLETED",
                                    url=adapter.page.url if adapter.page and not adapter.page.is_closed() else "",
                                    extracted_text=f"Opened: {ord_m.get('title') or target_val}",
                                    duration_s=time.perf_counter() - t0,
                                )
                    self.context_manager.add_user_turn(goal, source=input_source)
                    ctx_block = self.context_manager.format_prompt_block(
                        goal=goal,
                        interactive_marks=pre_perception.marks if pre_perception else None,
                        relevant_memories=relevant_mems,
                    )
                context_memory_ms = round((time.perf_counter() - t_cm0) * 1000.0, 2)

                if self.scope_resolver is not None and LLMScopeResolver.is_typing_or_followup_goal(
                    goal, has_active_page=bool(cur_url and cur_url != "about:blank")
                ):
                    try:
                        dec = await asyncio.to_thread(
                            self.scope_resolver.resolve,
                            goal=goal,
                            context_block=ctx_block,
                            active_site_label=cur_title or domain,
                            active_tab_index=cur_idx,
                        )
                    except Exception as scope_exc:
                        self.controller.status = "failed"
                        return ClosedLoopRunResult(
                            ok=False,
                            status="FAILED",
                            context_memory_ms=context_memory_ms,
                            url=cur_url,
                            error=f"Scope resolver failed: {scope_exc}",
                            duration_s=time.perf_counter() - t0,
                        )
                    scope_dec_dict = dec.model_dump()
                    if dec.concrete_query and self.context_manager is not None:
                        self.context_manager.last_query = dec.concrete_query
                    await self.controller.emit({"type": "scope_decision", **scope_dec_dict})

                    if dec.scope == "ask_user":
                        from shared.contracts.planner import PlannerResponse

                        if self.context_manager is not None:
                            self.context_manager.set_pending_clarification(
                                dec.clarification_question, dec.options, pending_scope=scope_dec_dict
                            )
                        self.controller.status = "idle"
                        return ClosedLoopRunResult(
                            ok=False,
                            status="CLARIFYING",
                            clarification=PlannerResponse(
                                session_id=str(uuid4()),
                                status="clarifying",
                                reply=dec.clarification_question or "Please clarify your target.",
                                action="await_user_input",
                                options=dec.options or None,
                            ),
                            scope_decision=scope_dec_dict,
                            context_memory_ms=context_memory_ms,
                            url=cur_url,
                            duration_s=time.perf_counter() - t0,
                        )

                    if dec.scope == "new_tab" and adapter._context is not None:
                        new_p = await adapter._context.new_page()
                        adapter._pages = [p for p in adapter._context.pages if not p.is_closed()]
                        adapter._active_page = new_p
                        adapter._last_snapshot = None
                        if dec.search_url:
                            await new_p.goto(dec.search_url, wait_until="domcontentloaded")
                            pre_perception = await perceive_page(new_p, output_dir=som_dir, llm_provider=None, goal=goal)

                planner_ctx = {}
                if ctx_block:
                    planner_ctx["session_context_block"] = ctx_block
                if scope_dec_dict:
                    planner_ctx["scope_decision"] = scope_dec_dict

            try:
                if re.match(r"^(?:open\s+(?:a\s+)?new\s+tab|new\s+tab)\.?$", (goal or "").strip(), re.I):
                    from uuid import uuid4 as _u4

                    _fast_nt = {
                        "workflow_spec": "Open a new tab",
                        "tasks": [
                            {
                                "task_id": str(_u4()),
                                "task_name": "Open new tab",
                                "description": "Open a new browser tab",
                                "task_type": "LEAF",
                                "required_tool": "browser_automation",
                                "inputs": {"action": "new_tab"},
                            }
                        ],
                    }
                    plan = _validate_and_build_planner_output(
                        raw_obj=_fast_nt,
                        workflow_id=_u4(),
                        session_id=str(_u4()),
                        model_name="deterministic-new-tab-fastpath",
                        allowed_tools={t.name for t in self.planner.tool_catalog},
                    )
                    resp = PlannerResponse(
                        session_id=plan.metadata.session_id or "",
                        status="ready",
                        reply=plan.model_dump_json(),
                        action="execute_plan",
                    )
                elif (
                    scope_dec_dict
                    and scope_dec_dict.get("scope") == "in_page"
                    and scope_dec_dict.get("target_element_ref")
                    and scope_dec_dict.get("concrete_query")
                ):
                    from uuid import uuid4 as _u4

                    _ref = str(scope_dec_dict["target_element_ref"])
                    _q = str(scope_dec_dict["concrete_query"])
                    _fast_raw = {
                        "workflow_spec": f"Search '{_q}' in current page",
                        "tasks": [
                            {
                                "task_id": str(_u4()),
                                "task_name": f"Type '{_q}'",
                                "description": f"Type '{_q}' into {_ref}",
                                "task_type": "LEAF",
                                "required_tool": "browser_automation",
                                "inputs": {"action": "type", "target": _ref, "value": _q},
                            },
                            {
                                "task_id": str(_u4()),
                                "task_name": "Submit search",
                                "description": "Press Enter to search",
                                "task_type": "LEAF",
                                "required_tool": "browser_automation",
                                "inputs": {"action": "press", "key": "Enter"},
                            },
                        ],
                    }
                    plan = _validate_and_build_planner_output(
                        raw_obj=_fast_raw,
                        workflow_id=_u4(),
                        session_id=str(_u4()),
                        model_name="deterministic-in-page-fastpath",
                        allowed_tools={t.name for t in self.planner.tool_catalog},
                    )
                    resp = PlannerResponse(
                        session_id=plan.metadata.session_id or "",
                        status="ready",
                        reply=plan.model_dump_json(),
                        action="execute_plan",
                    )
                else:
                    resp, plan = await asyncio.to_thread(
                        self.planner.predict_next_actions,
                        goal=goal,
                        context=planner_ctx,
                        perception=pre_perception,
                    )
            except Exception as llm_exc:
                err_txt = f"Planner failed: {llm_exc}"
                self.controller.status = "failed"
                await self.controller.emit({"type": "status", "status": "failed", "error": err_txt, "goal": goal})
                return ClosedLoopRunResult(
                    ok=False,
                    status="FAILED",
                    scope_decision=scope_dec_dict,
                    context_memory_ms=context_memory_ms,
                    action_log=[e.model_dump() for e in self.controller.action_log],
                    url=adapter.page.url if adapter.page and not adapter.page.is_closed() else "",
                    error=err_txt,
                    duration_s=time.perf_counter() - t0,
                )
            if resp.status == "clarifying" or plan is None:
                if self.context_manager is not None:
                    self.context_manager.set_pending_clarification(resp.reply, resp.options or [])
                self.controller.status = "idle"
                return ClosedLoopRunResult(
                    ok=False,
                    status="CLARIFYING",
                    clarification=resp,
                    scope_decision=scope_dec_dict,
                    context_memory_ms=context_memory_ms,
                    action_log=[e.model_dump() for e in self.controller.action_log],
                    duration_s=time.perf_counter() - t0,
                )

            raw_tasks = [t for t in plan.tasks if t.task_type == TaskType.LEAF]
            current_tasks = []
            prev_sig = None
            for t in raw_tasks:
                inp = t.inputs or {}
                sig = (
                    str(inp.get("action") or "").lower(),
                    str(inp.get("target") or "").lower(),
                    str(inp.get("value") or inp.get("text") or inp.get("url") or inp.get("direction") or "").lower(),
                )
                if sig == prev_sig and sig[0] in ("scroll", "type", "fill", "press", "open", "navigate", "go_back"):
                    continue
                prev_sig = sig
                current_tasks.append(t)
            self.controller.plan_summary = [
                {"step": i + 1, "task": t.task_name, "tool": t.required_tool}
                for i, t in enumerate(current_tasks)
            ]
            await self.controller.emit(
                {
                    "type": "plan",
                    "steps": self.controller.plan_summary,
                    "intent": str(getattr(self.planner, "last_predicted_intent", "") or ""),
                }
            )
            last_plan = plan
            idx = 0

            while idx < len(current_tasks):
                try:
                    await self.controller.checkpoint()
                except InterruptedError as intr:
                    halt_ms = self.controller.record_halted()
                    if self.controller.redirect_goal:
                        new_goal = self.controller.redirect_goal
                        self.controller._stop_requested = False
                        self.controller._redirect_goal = None
                        self.controller.status = "thinking"
                        cur_perc = None
                        if adapter.page and not adapter.page.is_closed():
                            cur_perc = await perceive_page(adapter.page, output_dir=som_dir, llm_provider=None, goal=new_goal)
                        re_resp, new_plan = await asyncio.to_thread(
                            self.planner.replan_after_step,
                            goal=new_goal,
                            completed_tasks=[s["task"] for s in completed_steps],
                            observed_result=f"User interrupted and redirected to: {new_goal}",
                            perception=cur_perc,
                        )
                        replan_count += 1
                        if new_plan is not None:
                            last_plan = new_plan
                            current_tasks = [t for t in new_plan.tasks if t.task_type == TaskType.LEAF]
                            idx = 0
                            continue
                    return ClosedLoopRunResult(
                        ok=False,
                        status="STOPPED",
                        plan=last_plan,
                        completed_steps=completed_steps,
                        action_log=[e.model_dump() for e in self.controller.action_log],
                        replan_count=replan_count,
                        stop_halt_ms=halt_ms,
                        url=adapter.page.url if adapter.page else "",
                        error=str(intr),
                        duration_s=time.perf_counter() - t0,
                    )

                self.controller.status = "acting"
                task = current_tasks[idx]
                cur_page_url = adapter.page.url if adapter.page and not adapter.page.is_closed() else ""
                dom_ok, dom_reason = check_pre_action_policy(
                    task, current_url=cur_page_url, allowed_domains=self.allowed_domains
                )
                if not dom_ok:
                    self.audit_logger.append_event(
                        {
                            "event": "pre_action_blocked",
                            "goal": goal,
                            "task": task.task_name,
                            "tool": task.required_tool,
                            "current_url": cur_page_url,
                            "target_url": (task.inputs or {}).get("url", ""),
                            "reason": dom_reason,
                        }
                    )
                    self.controller.status = "failed"
                    return ClosedLoopRunResult(
                        ok=False,
                        status="BLOCKED_DOMAIN",
                        plan=last_plan,
                        completed_steps=completed_steps,
                        action_log=[e.model_dump() for e in self.controller.action_log],
                        safety_blocked_task=task.task_name,
                        replan_count=replan_count,
                        url=cur_page_url,
                        error=dom_reason,
                        duration_s=time.perf_counter() - t0,
                    )

                step_t0 = time.perf_counter()
                perception: PerceptionSnapshot | None = None
                if adapter.page and not adapter.page.is_closed():
                    await dismiss_overlays(adapter.page)
                    perception = await self._observe_cached(adapter, som_dir, goal)

                # Bug 2: run safety gate in parallel with cursor movement (non-blocking, auto-approves non-risky actions)
                s_dec = evaluate_task_safety(task)
                if s_dec.requires_confirmation:
                    async def _move_cursor_preview():
                        if self.visible_overlay and perception and adapter.page and not adapter.page.is_closed():
                            try:
                                target_p = self._resolve_target(perception, dict(task.inputs or {}))
                                mid, box = find_mark_bbox(
                                    perception.marks,
                                    ref=target_p if isinstance(target_p, str) else None,
                                    name_hint=str((task.inputs or {}).get("target") or ""),
                                )
                                if box:
                                    await move_agent_cursor(
                                        adapter.page,
                                        box.x + box.width / 2.0,
                                        box.y + box.height / 2.0,
                                        label=f"confirm: {task.task_name[:20]}",
                                        trigger_ripple=False,
                                        wait_ms=0,
                                    )
                            except Exception:
                                pass

                    async def _check_confirm() -> bool:
                        if self.async_confirm_fn is not None:
                            return bool(await self.async_confirm_fn(task, s_dec))
                        if self.confirm_fn is not None:
                            return bool(self.confirm_fn(task, s_dec))
                        return False

                    _mv, allowed = await asyncio.gather(_move_cursor_preview(), _check_confirm())
                else:
                    allowed = True

                if not allowed:
                    self.audit_logger.append_event(
                        {
                            "event": "safety_confirmation_required",
                            "goal": goal,
                            "task": task.task_name,
                            "tool": task.required_tool,
                            "risk_level": s_dec.risk_level,
                            "reason": s_dec.reason,
                        }
                    )
                    self.controller.status = "paused"
                    return ClosedLoopRunResult(
                        ok=False,
                        status="CONFIRMATION_REQUIRED",
                        plan=last_plan,
                        completed_steps=completed_steps,
                        action_log=[e.model_dump() for e in self.controller.action_log],
                        safety_blocked_task=task.task_name,
                        replan_count=replan_count,
                        url=adapter.page.url if adapter.page else "",
                        error=s_dec.reason,
                        duration_s=time.perf_counter() - t0,
                    )

                ok_step, err_msg, ext = await self._run_leaf_browser_task(adapter, task, perception)
                if ok_step and str((task.inputs or {}).get("action") or "").lower() in (
                    "click",
                    "type",
                    "fill",
                    "select",
                    "press",
                    "open",
                    "scroll",
                    "switch_tab",
                ):
                    self._snapshot_cache.clear()
                step_ms = (time.perf_counter() - step_t0) * 1000.0
                entry = self.controller.append_log(
                    step=len(self.controller.action_log) + 1,
                    action=str((task.inputs or {}).get("action") or task.task_name),
                    target=str((task.inputs or {}).get("target") or (task.inputs or {}).get("url") or ""),
                    tool=task.required_tool,
                    result="ok" if ok_step else f"failed: {err_msg}",
                    duration_ms=round(step_ms, 2),
                )
                self.audit_logger.append_event(
                    {
                        "event": "action_executed",
                        "goal": goal,
                        "step": entry.step,
                        "action": entry.action,
                        "target": entry.target,
                        "tool": entry.tool,
                        "result": entry.result,
                        "duration_ms": entry.duration_ms,
                        "url": adapter.page.url if adapter.page and not adapter.page.is_closed() else "",
                    }
                )
                await self.controller.emit({"type": "action_log", "entry": entry.model_dump()})

                if ok_step:
                    if ext:
                        extracted_chunks.append(ext)
                    cur_url = adapter.page.url if adapter.page and not adapter.page.is_closed() else ""
                    if self.context_manager is not None:
                        _u, _t, cur_t_idx, _tabs = await self._collect_tab_state(adapter)
                        self.context_manager.update_browser_state(
                            active_url=cur_url, active_title=_t, active_tab_index=cur_t_idx, open_tabs=_tabs
                        )
                        self.context_manager.record_action(
                            action=entry.action,
                            target=entry.target,
                            tool=entry.tool,
                            result="ok",
                            url=cur_url,
                            tab_index=cur_t_idx,
                        )
                        if entry.action == "click" and cur_url and cur_url != "about:blank":
                            self.context_manager.record_opened_item(
                                title=_t, url=cur_url, ref=entry.target, tab_id=cur_t_idx
                            )
                    completed_steps.append(
                        {"task": task.task_name, "tool": task.required_tool, "url": cur_url, "ok": True}
                    )
                    # Human-in-the-Loop guard: pause whenever navigation lands on a Sign-In / Password / OTP / CAPTCHA gate
                    if adapter.page and not adapter.page.is_closed():
                        try:
                            cur_title = await adapter.page.title()
                        except Exception:
                            cur_title = ""
                        snap_txt = (
                            adapter._last_snapshot.tree_text
                            if (adapter._last_snapshot and adapter._last_snapshot.url == cur_url)
                            else ""
                        )
                        auth_msg = detect_auth_required(cur_url, cur_title, snap_txt)
                        if auth_msg:
                            await self.controller.emit(
                                {"type": "auth_required", "reason": auth_msg, "url": cur_url, "title": cur_title}
                            )
                            self.controller.status = "paused"
                            return ClosedLoopRunResult(
                                ok=False,
                                status="AUTH_REQUIRED",
                                plan=last_plan,
                                scope_decision=scope_dec_dict,
                                context_memory_ms=context_memory_ms,
                                completed_steps=completed_steps,
                                action_log=[e.model_dump() for e in self.controller.action_log],
                                replan_count=replan_count,
                                url=cur_url,
                                error=auth_msg,
                                duration_s=time.perf_counter() - t0,
                            )
                    idx += 1
                    continue

                # Healing stage 4: replan cleanly using updated live perception + failure reason
                if replan_count >= self.max_replans:
                    self.controller.status = "failed"
                    await self.controller.emit({"type": "status", "status": "failed", "error": err_msg, "goal": goal})
                    return ClosedLoopRunResult(
                        ok=False,
                        status="FAILED",
                        plan=last_plan,
                        completed_steps=completed_steps,
                        action_log=[e.model_dump() for e in self.controller.action_log],
                        replan_count=replan_count,
                        url=adapter.page.url if adapter.page else "",
                        error=err_msg,
                        duration_s=time.perf_counter() - t0,
                    )

                replan_count += 1
                self.controller.status = "thinking"
                await self.controller.emit({"type": "scope_decision", "status_line": f"Retrying: replanning ({replan_count}/{self.max_replans})"})
                if adapter.page and not adapter.page.is_closed():
                    perception = await self._observe_cached(adapter, som_dir, goal, force_refresh=True)
                done_names = [s["task"] for s in completed_steps]
                try:
                    re_resp, new_plan = await asyncio.to_thread(
                        self.planner.replan_after_step,
                        goal=goal,
                        completed_tasks=done_names,
                        observed_result=err_msg,
                        perception=perception,
                        context=planner_ctx,
                    )
                except Exception as llm_exc:
                    err_full = f"{err_msg} (replan failed: {llm_exc})"
                    self.controller.status = "failed"
                    await self.controller.emit({"type": "status", "status": "failed", "error": err_full, "goal": goal})
                    return ClosedLoopRunResult(
                        ok=False,
                        status="FAILED",
                        plan=last_plan,
                        scope_decision=scope_dec_dict,
                        context_memory_ms=context_memory_ms,
                        completed_steps=completed_steps,
                        action_log=[e.model_dump() for e in self.controller.action_log],
                        replan_count=replan_count,
                        url=adapter.page.url if adapter.page and not adapter.page.is_closed() else "",
                        error=err_full,
                        duration_s=time.perf_counter() - t0,
                    )
                if re_resp.status == "clarifying" or new_plan is None:
                    self.controller.status = "idle"
                    return ClosedLoopRunResult(
                        ok=False,
                        status="CLARIFYING",
                        clarification=re_resp,
                        scope_decision=scope_dec_dict,
                        context_memory_ms=context_memory_ms,
                        completed_steps=completed_steps,
                        action_log=[e.model_dump() for e in self.controller.action_log],
                        replan_count=replan_count,
                        duration_s=time.perf_counter() - t0,
                    )
                last_plan = new_plan
                current_tasks = [t for t in new_plan.tasks if t.task_type == TaskType.LEAF]
                idx = 0

            final_url = adapter.page.url if adapter.page and not adapter.page.is_closed() else ""
            if not extracted_chunks and adapter.page and not adapter.page.is_closed():
                res_txt = await adapter.extract_text()
                if res_txt.success and res_txt.data.get("text"):
                    extracted_chunks.append(str(res_txt.data["text"]))

            if self.context_manager is not None:
                self.context_manager.clear_pending_clarification()
                self.context_manager.add_assistant_turn(f"Completed '{goal}' on {final_url}")

            if self.memory_store is not None:
                from urllib.parse import urlparse

                dom = (urlparse(final_url).hostname or "").lower() if final_url else ""
                if scope_dec_dict and scope_dec_dict.get("scope") in ("in_page", "new_tab") and dom:
                    self.memory_store.remember(
                        kind="strategy",
                        key=f"search_scope:{dom}",
                        value=f"On {dom}, use {scope_dec_dict['scope']} search ({scope_dec_dict.get('reason', '')})",
                        site=dom,
                        tags=[dom, scope_dec_dict["scope"]],
                        source="observed",
                        url=final_url,
                    )
                if scope_dec_dict and scope_dec_dict.get("concrete_query"):
                    self.memory_store.remember(
                        kind="topic",
                        key=f"interest:{scope_dec_dict['concrete_query'][:40]}",
                        value=str(scope_dec_dict["concrete_query"]),
                        site=dom,
                        tags=["topic", dom],
                        source="observed",
                        url=final_url,
                    )
                self.memory_store.append_session_summary(
                    f"Goal: {goal[:100]} -> Completed on {final_url or 'browser'}",
                    url=final_url,
                )

            self.controller.status = "done"
            return ClosedLoopRunResult(
                ok=True,
                status="COMPLETED",
                plan=last_plan,
                scope_decision=scope_dec_dict,
                context_memory_ms=context_memory_ms,
                completed_steps=completed_steps,
                action_log=[e.model_dump() for e in self.controller.action_log],
                replan_count=replan_count,
                extracted_text="\n".join(extracted_chunks)[:2000],
                url=final_url,
                duration_s=time.perf_counter() - t0,
            )
        finally:
            if owns_adapter:
                await adapter.close()
