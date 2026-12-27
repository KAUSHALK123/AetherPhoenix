import asyncio
import os
import secrets
import time
import tempfile
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from aetherphoenix import ContextManager, LLMScopeResolver, PersistentMemoryStore
from browser_engine import BrowserAdapter
from llm_planner import (
    ExecutionController,
    GoalInputLayer,
    LLMPlanner,
    LLMSupervisedRunner,
    MockLLMProvider,
    build_llm_provider,
)
from llm_planner.safety import SafetyDecision
from shared.contracts.task import Task


def resolve_overlay_token() -> str:
    """Returns configured `AETHER_OVERLAY_TOKEN` or generates a process-local secret."""
    tok = os.getenv("AETHER_OVERLAY_TOKEN", "").strip()
    if not tok:
        tok = secrets.token_urlsafe(24)
        os.environ["AETHER_OVERLAY_TOKEN"] = tok
    return tok


class GoalRequest(BaseModel):
    text: str | None = None
    voice_audio_path: str | None = None
    auto_confirm_voice: bool = False
    cdp_url: str | None = None


class VoiceBlobRequest(BaseModel):
    audio_b64: str
    ext: str = "webm"


class TranscriptConfirmRequest(BaseModel):
    confirmed_goal: str
    cdp_url: str | None = None


class ControlRequest(BaseModel):
    command: str  # pause | resume | stop | interrupt
    new_goal: str | None = None


class SafetyConfirmRequest(BaseModel):
    request_id: str
    approved: bool


class FormRunRequest(BaseModel):
    prompt: str
    use_saved_profile: bool = False
    cdp_url: str | None = None


class MemoryControlRequest(BaseModel):
    command: str  # list | delete | clear | clear_session | off | on
    entry_id: str | None = None


class ClarifyReplyRequest(BaseModel):
    choice: str
    site: str | None = None


class OverlayAPIService:
    """Holds localhost overlay runtime state, WS subscribers, safety futures, context, and memory."""

    def __init__(
        self,
        token: str | None = None,
        use_mock_if_no_key: bool = True,
        memory_dir: str | Path | None = None,
    ) -> None:
        self.token = token or resolve_overlay_token()
        self.use_mock_if_no_key = use_mock_if_no_key
        self.clients: list[WebSocket] = []
        self.controller = ExecutionController(on_event=self._on_controller_event)
        self.input_layer = GoalInputLayer()
        self.context_manager = ContextManager()
        self.memory_store = PersistentMemoryStore(memory_dir=memory_dir)
        self.pending_transcript: str | None = None
        self.pending_confirmations: dict[str, tuple[asyncio.Future[bool], dict[str, Any]]] = {}
        self.active_task: asyncio.Task[Any] | None = None
        self.last_result: dict[str, Any] | None = None
        self.cdp_url: str | None = os.getenv("AETHER_CDP_URL") or None
        self.adapter: BrowserAdapter | None = None
        self.active_is_form: bool = False
        self.paused_goal: str | None = None
        self.llm_provider_override: str | None = None

    @staticmethod
    def classify_intent(goal: str, active_url: str = "", active_is_form: bool = False) -> str:
        """Classifies user goal into form_inspect | form_fill | browse | research | other (Item 3)."""
        low = (goal or "").lower()
        if any(
            k in low
            for k in (
                "what details does this form",
                "what are the fields",
                "what else is in this form",
                "what other details are in this form",
                "list the fields",
                "show form fields",
            )
        ):
            return "form_inspect"
        if any(
            k in low
            for k in (
                "fill the form",
                "fill in the form",
                "fill in the missing fields",
                "missing fields",
                "submit the form",
                "enter my name",
                "from the dropdown",
                "in the dropdown",
            )
        ):
            return "form_fill"
        if active_is_form and any(k in low for k in ("fill", "choose", "select", "submit", "leave", "empty")):
            return "form_fill"
        if any(k in low for k in ("research", "find out about", "compare sources", "what is the latest", "summarize", "tell me the")):
            return "research"
        if any(k in low for k in ("open", "search", "click", "scroll", "go back", "tab")):
            return "browse"
        return "other"

    async def _on_controller_event(self, payload: dict[str, Any]) -> None:
        await self.broadcast(payload)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self.clients):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            if ws in self.clients:
                self.clients.remove(ws)

    def _build_planner(self) -> LLMPlanner:
        try:
            prov = build_llm_provider(provider_name=self.llm_provider_override)
        except Exception:
            if not self.use_mock_if_no_key:
                raise
            prov = MockLLMProvider()
        return LLMPlanner(provider=prov)

    async def _ensure_adapter(self, cdp_url: str | None = None) -> BrowserAdapter:
        target_cdp = cdp_url or self.cdp_url
        if target_cdp:
            from browser_engine.cdp_attach import attach_to_cdp_browser

            self.adapter = await attach_to_cdp_browser(target_cdp)
            return self.adapter
        if self.adapter is None:
            self.adapter = BrowserAdapter(headless=False)
        return self.adapter

    async def request_overlay_confirmation(
        self, title: str, detail: str, risk_level: str = "HIGH", timeout_s: float = 25.0
    ) -> bool:
        req_id = uuid4().hex[:10]
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[bool] = loop.create_future()
        info = {
            "request_id": req_id,
            "title": title,
            "detail": detail,
            "risk_level": risk_level,
            "timeout_s": int(timeout_s),
        }
        self.pending_confirmations[req_id] = (fut, info)
        await self.broadcast({"type": "confirm_required", **info})
        try:
            return await asyncio.wait_for(fut, timeout=timeout_s)
        except asyncio.TimeoutError:
            await self.broadcast({"type": "confirm_timeout", "request_id": req_id})
            return False
        finally:
            self.pending_confirmations.pop(req_id, None)

    async def start_goal(self, goal: str, cdp_url: str | None = None) -> None:
        if self.active_task and not self.active_task.done():
            self.controller.interrupt(goal)
            return

        if (goal or "").strip().lower() == "continue" and self.paused_goal:
            goal = self.paused_goal
            self.paused_goal = None

        self.controller.reset()
        self.last_result = None
        self.controller.status = "thinking"
        self.controller.transcript = goal
        await self.broadcast({"type": "status", "status": "thinking", "goal": goal})

        async def _run():
            try:
                adapter = await self._ensure_adapter(cdp_url=cdp_url)
                cur_u = adapter.page.url if (adapter.page and not adapter.page.is_closed()) else ""
                intent = self.classify_intent(goal, active_url=cur_u, active_is_form=self.active_is_form)
                if intent == "form_fill":
                    from forms import run_smart_form_workflow

                    self.active_is_form = True

                    async def _c_tab(candidates):
                        top = candidates[0]
                        return await self.request_overlay_confirmation(
                            f"Confirm Target Form Tab [{top.tab_index}]",
                            f"Select [{top.tab_index}] ({top.title})?",
                            "MEDIUM",
                        )

                    async def _c_sens(row):
                        return await self.request_overlay_confirmation(
                            f"Confirm Sensitive Field: {row.label}",
                            f"Allow filling '{row.label}' ({row.field_type})?",
                            "CRITICAL",
                        )

                    async def _c_sub(report):
                        await self.broadcast(
                            {
                                "type": "form_info",
                                "message": report.discovery_message,
                                "preview_table": report.preview_table,
                                "missing_fields": report.missing_fields,
                            }
                        )
                        return await self.request_overlay_confirmation(
                            "Final Form Submit Review",
                            f"{report.discovery_message}. Missing: {report.missing_fields or 'none'}. Submit now?",
                            "HIGH",
                        )

                    disc, _fplan, rep = await run_smart_form_workflow(
                        adapter=adapter,
                        prompt_text=goal,
                        confirm_tab_fn=_c_tab,
                        confirm_sensitive_fn=_c_sens,
                        confirm_submit_fn=_c_sub,
                    )
                    self.last_result = {
                        "ok": True,
                        "status": "COMPLETED" if rep.submitted else "CONFIRMATION_REQUIRED",
                        "intent": "form_fill",
                        "missing_fields": rep.missing_fields,
                        "filled_count": rep.filled_count,
                        "verified_count": rep.verified_count,
                        "discovery": disc.model_dump(mode="json"),
                        "url": adapter.page.url if adapter.page else "",
                    }
                    self.controller.status = "done"
                    await self.broadcast({"type": "completed", "result": self.last_result})
                    return

                planner = self._build_planner()

                async def _async_confirm(task: Task, dec: SafetyDecision) -> bool:
                    # Non-blocking async confirmation emitted immediately (<500ms) over WS
                    return await self.request_overlay_confirmation(
                        task.task_name, dec.reason, dec.risk_level, timeout_s=25.0
                    )

                runner = LLMSupervisedRunner(
                    planner=planner,
                    adapter=adapter,
                    async_confirm_fn=_async_confirm,
                    controller=self.controller,
                    visible_overlay=True,
                    context_manager=self.context_manager,
                    memory_store=self.memory_store,
                    scope_resolver=LLMScopeResolver(planner.provider),
                )
                res = await runner.run(goal)
                self.last_result = res.model_dump(mode="json")
                if res.status == "AUTH_REQUIRED":
                    self.paused_goal = goal
                if res.status == "CLARIFYING" and res.clarification is not None:
                    await self.broadcast(
                        {
                            "type": "clarification",
                            "question": res.clarification.reply,
                            "options": res.clarification.options or [],
                        }
                    )
                await self.broadcast({"type": "completed", "result": self.last_result})
            except Exception as exc:
                self.controller.status = "failed"
                self.last_result = {"ok": False, "status": "FAILED", "error": str(exc)}
                await self.broadcast({"type": "status", "status": "failed", "error": str(exc)})

        self.active_task = asyncio.create_task(_run())


def create_app(service: OverlayAPIService | None = None) -> FastAPI:
    svc = service or OverlayAPIService()
    app = FastAPI(title="AetherPhoenix Local Overlay API", version="1.0.0")
    app.state.overlay_service = svc

    def verify_token(
        authorization: str | None = Header(default=None),
        token: str | None = Query(default=None),
    ) -> str:
        supplied = token
        if not supplied and authorization and authorization.lower().startswith("bearer "):
            supplied = authorization[7:].strip()
        if not supplied or not secrets.compare_digest(supplied, svc.token):
            raise HTTPException(status_code=401, detail="Invalid or missing overlay API token")
        return supplied

    @app.get("/health")
    async def health():
        return {"ok": True, "service": "aether_overlay_api"}

    @app.get("/status")
    async def get_status(_tok: str = Depends(verify_token)):
        return {
            "status": svc.controller.status,
            "transcript": svc.controller.transcript,
            "pending_transcript": svc.pending_transcript,
            "plan_summary": svc.controller.plan_summary,
            "action_log": [e.model_dump() for e in svc.controller.action_log],
            "pending_confirmations": [v[1] for v in svc.pending_confirmations.values()],
            "last_result": svc.last_result,
            "stop_halt_ms": svc.controller.stop_halt_ms,
        }

    @app.post("/goal")
    async def submit_goal(req: GoalRequest, _tok: str = Depends(verify_token)):
        t_start = time.perf_counter()
        if req.voice_audio_path:
            svc.controller.status = "listening"
            await svc.broadcast({"type": "status", "status": "listening"})
            tc = svc.input_layer.from_voice(req.voice_audio_path)
            svc.pending_transcript = tc.raw_transcript
            svc.controller.transcript = tc.raw_transcript
            await svc.broadcast({"type": "transcript", "transcript": tc.raw_transcript, "confirmed": req.auto_confirm_voice})
            if not req.auto_confirm_voice:
                return {
                    "ok": True,
                    "status": "awaiting_transcript_confirm",
                    "transcript": tc.raw_transcript,
                    "reaction_ms": round((time.perf_counter() - t_start) * 1000.0, 2),
                }
            await svc.start_goal(tc.raw_transcript, cdp_url=req.cdp_url)
            return {
                "ok": True,
                "status": svc.controller.status,
                "transcript": tc.raw_transcript,
                "reaction_ms": round((time.perf_counter() - t_start) * 1000.0, 2),
            }

        if not req.text or not req.text.strip():
            raise HTTPException(status_code=400, detail="Either 'text' or 'voice_audio_path' is required.")
        tc = svc.input_layer.from_text(req.text)
        await svc.start_goal(tc.confirmed_goal, cdp_url=req.cdp_url)
        return {
            "ok": True,
            "status": svc.controller.status,
            "transcript": tc.confirmed_goal,
            "reaction_ms": round((time.perf_counter() - t_start) * 1000.0, 2),
        }

    @app.post("/goal/voice")
    async def submit_voice_blob(req: VoiceBlobRequest, _tok: str = Depends(verify_token)):
        import base64

        raw = base64.b64decode(req.audio_b64)
        with tempfile.NamedTemporaryFile(suffix=f".{req.ext.strip('.')}", delete=False) as tf:
            tf.write(raw)
            tmp_path = tf.name
        try:
            tc = svc.input_layer.from_voice(tmp_path)
            svc.pending_transcript = tc.raw_transcript
            svc.controller.transcript = tc.raw_transcript
            await svc.broadcast({"type": "transcript", "transcript": tc.raw_transcript, "confirmed": False})
            return {"ok": True, "transcript": tc.raw_transcript}
        finally:
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except Exception:
                pass

    @app.post("/transcript/confirm")
    async def confirm_transcript(req: TranscriptConfirmRequest, _tok: str = Depends(verify_token)):
        svc.pending_transcript = None
        await svc.start_goal(req.confirmed_goal.strip(), cdp_url=req.cdp_url)
        return {"ok": True, "status": svc.controller.status, "goal": req.confirmed_goal.strip()}

    @app.post("/control")
    async def control_execution(req: ControlRequest, _tok: str = Depends(verify_token)):
        cmd = req.command.lower().strip()
        if cmd == "pause":
            svc.controller.pause()
        elif cmd == "resume":
            svc.controller.resume()
        elif cmd == "stop":
            svc.controller.stop()
        elif cmd == "interrupt":
            svc.controller.interrupt(req.new_goal)
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported control command: {req.command}")
        await svc.broadcast({"type": "status", "status": svc.controller.status})
        return {"ok": True, "status": svc.controller.status}

    @app.post("/confirm")
    async def confirm_action(req: SafetyConfirmRequest, _tok: str = Depends(verify_token)):
        entry = svc.pending_confirmations.get(req.request_id)
        if not entry:
            raise HTTPException(status_code=404, detail=f"Unknown confirmation request_id: {req.request_id}")
        fut, _info = entry
        if not fut.done():
            fut.set_result(bool(req.approved))
        return {"ok": True, "request_id": req.request_id, "approved": req.approved}

    @app.get("/tabs")
    async def list_tabs(cdp_url: str | None = Query(default=None), _tok: str = Depends(verify_token)):
        from browser_engine.cdp_attach import list_open_tabs

        tabs = await list_open_tabs(cdp_url or svc.cdp_url, adapter=svc.adapter)
        return {"ok": True, "tabs": tabs}

    @app.post("/clarify")
    async def clarify_reply(req: ClarifyReplyRequest, _tok: str = Depends(verify_token)):
        choice = (req.choice or "").strip()
        if not choice:
            raise HTTPException(status_code=400, detail="Clarification choice cannot be empty.")
        from aetherphoenix.scope_resolver import is_scope_override_phrase

        ov = is_scope_override_phrase(choice) or ("new tab" if "new tab" in choice.lower() else None)
        if ov and svc.memory_store.enabled:
            site = req.site or svc.context_manager.active_tab.domain or "general"
            svc.memory_store.record_scope_preference(site, ov, reason=choice)
        svc.context_manager.clear_pending_clarification()
        await svc.start_goal(choice)
        return {"ok": True, "status": svc.controller.status, "chosen": choice}

    @app.post("/provider/switch")
    async def switch_provider(body: dict[str, Any], _tok: str = Depends(verify_token)):
        prov = str(body.get("provider") or "groq").lower().strip()
        if prov not in ("groq", "ollama"):
            raise HTTPException(status_code=400, detail="Unsupported provider")
        svc.llm_provider_override = prov
        return {"ok": True, "provider": prov}

    @app.post("/memory/control")
    async def memory_control(req: MemoryControlRequest, _tok: str = Depends(verify_token)):
        cmd = req.command.lower().strip()
        if cmd == "list":
            entries = [e.model_dump() for e in svc.memory_store._load_raw()]
            return {"ok": True, "enabled": svc.memory_store.enabled, "count": len(entries), "entries": entries}
        if cmd == "delete":
            if not req.entry_id:
                raise HTTPException(status_code=400, detail="entry_id required for delete.")
            return {"ok": svc.memory_store.delete_entry(req.entry_id), "deleted_id": req.entry_id}
        if cmd == "clear":
            svc.memory_store.clear_all(session_only=False)
            return {"ok": True, "cleared": "all"}
        if cmd == "clear_session":
            svc.memory_store.clear_all(session_only=True)
            return {"ok": True, "cleared": "sessions"}
        if cmd == "off":
            svc.memory_store.set_enabled(False)
            return {"ok": True, "enabled": False}
        if cmd == "on":
            svc.memory_store.set_enabled(True)
            return {"ok": True, "enabled": True}
        raise HTTPException(status_code=400, detail=f"Unsupported memory command: {req.command}")

    @app.post("/forms/run")
    async def run_smart_form(req: FormRunRequest, _tok: str = Depends(verify_token)):
        from forms import run_smart_form_workflow

        adapter = await svc._ensure_adapter(cdp_url=req.cdp_url)

        async def _confirm_tab(candidates):
            if "this form" in (req.goal or "").lower() or "this page" in (req.goal or "").lower() or len(candidates) <= 1:
                return True
            top = candidates[0]
            listing = "\n".join(f"[{c.tab_index}] {c.title} — {c.url}" for c in candidates)
            return await svc.request_overlay_confirmation(
                f"Confirm Target Form Tab [{top.tab_index}]",
                f"Select top candidate tab [{top.tab_index}] ({top.title})?\n{listing}",
                "MEDIUM",
            )

        async def _confirm_sensitive(row):
            return await svc.request_overlay_confirmation(
                f"Confirm Sensitive Field: {row.label}",
                f"Allow filling sensitive field '{row.label}' ({row.field_type})?",
                "CRITICAL",
            )

        async def _confirm_submit(report):
            await svc.broadcast(
                {
                    "type": "form_info",
                    "message": report.discovery_message,
                    "preview_table": report.preview_table,
                    "missing_fields": report.missing_fields,
                }
            )
            return await svc.request_overlay_confirmation(
                "Final Form Submit Review",
                f"{report.discovery_message}. Filled {report.verified_count}/{report.filled_count} verified fields.\n"
                f"Validation errors: {report.validation_errors or 'none'}\nSubmit now?",
                "HIGH",
            )

        discovery, plan, report = await run_smart_form_workflow(
            adapter=adapter,
            prompt_text=req.prompt,
            confirm_tab_fn=_confirm_tab,
            confirm_sensitive_fn=_confirm_sensitive,
            confirm_submit_fn=_confirm_submit,
            use_saved_profile=req.use_saved_profile,
        )
        return {
            "ok": True,
            "discovery": discovery.model_dump(mode="json"),
            "plan": plan.model_dump(mode="json"),
            "report": report.model_dump(mode="json"),
        }

    @app.websocket("/ws")
    async def overlay_ws(ws: WebSocket, token: str | None = Query(default=None)):
        if not token or not secrets.compare_digest(token, svc.token):
            await ws.close(code=1008)
            return
        await ws.accept()
        svc.clients.append(ws)
        try:
            await ws.send_json({"type": "status", "status": svc.controller.status})
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            if ws in svc.clients:
                svc.clients.remove(ws)

    return app


app = create_app()
