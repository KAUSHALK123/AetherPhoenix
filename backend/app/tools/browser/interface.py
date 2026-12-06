import logging
import time
from typing import Any, Optional

from shared.contracts.capability import Capability
from shared.contracts.execution import ExecutionMetrics, ExecutionResult, TaskError
from shared.contracts.permission import PermissionType
from shared.contracts.task import Task, TaskCategory
from shared.contracts.tool import Tool, ToolHealth, ToolState

from app.engine.registry import CapabilityRegistry
from app.tools.adapter import BaseToolAdapter
from app.tools.browser.controller import BrowserActionError, BrowserController
from app.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)


def register_browser_capability(
    tool_registry: ToolRegistry,
    cap_registry: Optional[CapabilityRegistry] = None,
    worker_agent: Optional[Any] = None,
    permission_manager: Optional[Any] = None,
):
    """Registers the browser tool and capability into the system."""
    browser_tool = Tool(
        name="browser_automation",
        version="1.0.0",
        status=ToolState.READY,
        health=ToolHealth.HEALTHY,
        adapter="browser_adapter",
        dependencies=["playwright"],
        required_permissions=[
            PermissionType.BROWSER_ACCESS.value,
            PermissionType.INTERNET.value,
        ],
    )
    tool_registry.register(browser_tool)

    if cap_registry is not None:
        browser_cap = Capability(
            name="web_searcher",
            description="Searches and extracts content from the web",
            category=TaskCategory.BROWSER,
            required_tools=["browser_automation"],
        )
        cap_registry.register(browser_cap)

    if worker_agent is not None:
        adapter = BrowserAdapter(permission_manager=permission_manager)
        worker_agent.register_adapter("browser_adapter", adapter)
        worker_agent.register_adapter(
            "app.tools.browser.interface.BrowserAdapter", adapter
        )


class BrowserAdapter(BaseToolAdapter):
    """
    Adapter that connects the Worker Agent to the Browser Controller.
    Implements the BaseToolAdapter interface.
    """

    def __init__(
        self,
        controller: Optional[BrowserController] = None,
        permission_manager: Optional[Any] = None,
    ):
        self.controller = controller or BrowserController(
            permission_manager=permission_manager
        )

    async def _emit_live_frame(
        self,
        action: str,
        target_label: str,
        reason: str = "",
        value: Optional[str] = None,
        selector: Optional[str] = None,
        step_index: Optional[int] = None,
        total_steps: int = 1,
    ) -> None:
        """Captures viewport screenshot + target cursor/box and broadcasts to Live Agent View."""
        try:
            import base64

            from app.services.notification_service import get_notification_service
            from app.tools.browser.live_session import (
                CursorPoint,
                HighlightBox,
                get_live_agent_session,
            )

            page = self.controller.page
            if not page:
                return

            session = get_live_agent_session()
            session.state = "running" if session.state == "idle" else session.state
            await session.wait_if_paused()

            cursor = None
            hbox = None
            if selector:
                try:
                    box = await page.locator(selector).first.bounding_box(timeout=1000)
                    if box:
                        hbox = HighlightBox(
                            x=float(box["x"]),
                            y=float(box["y"]),
                            width=float(box["width"]),
                            height=float(box["height"]),
                        )
                        cursor = CursorPoint(
                            x=float(box["x"] + box["width"] / 2.0),
                            y=float(box["y"] + box["height"] / 2.0),
                        )
                except Exception:
                    pass

            raw_png = await page.screenshot(type="png")
            b64 = base64.b64encode(raw_png).decode("ascii")
            idx = step_index if step_index is not None else (len(session.timeline) + 1)
            step = session.record_step(
                step_index=idx,
                total_steps=max(total_steps, idx),
                action=action,
                target_label=target_label,
                reason=reason,
                value=value,
                screenshot_b64=b64,
                cursor=cursor,
                highlight_box=hbox,
            )
            cm = get_notification_service().connection_manager
            await session.broadcast_frame(step, cm)
        except InterruptedError:
            raise
        except Exception as e:
            logger.debug(f"Live frame broadcast skipped: {e}")

    async def execute(self, task: Task) -> ExecutionResult:
        """
        Executes a browser task by interpreting its inputs and calling the controller.
        """
        start_time = time.time()
        logs = []
        inputs = (
            getattr(task, "input_parameters", {}) or getattr(task, "inputs", {}) or {}
        )
        action = inputs.get("action")
        workflow_id = task.workflow_id
        task_id = task.task_id

        res = None
        try:
            if action in ("status", "ping", "check_health"):
                logs.append(f"Browser health check: {action}")
                output = {"status": "ok", "action": action, "available": True}

            elif action == "start_session":
                headless = inputs.get("headless", False)
                persistent = inputs.get("persistent", True)
                user_data_dir = inputs.get("user_data_dir")
                logs.append(
                    f"Starting browser session (headless={headless}, persistent={persistent})..."
                )
                res = await self.controller.start_session(
                    workflow_id=workflow_id,
                    task_id=task_id,
                    headless=headless,
                    persistent=persistent,
                    user_data_dir=user_data_dir,
                )
                output = res.data

            elif action in ("resume", "resume_handoff"):
                logs.append("Resuming browser human handoff...")
                success = self.controller.resume_human_handoff(
                    workflow_id=workflow_id,
                    task_id=task_id,
                )
                output = {"resumed": success}

            elif action == "close_session":
                logs.append("Closing browser session...")
                res = await self.controller.close_session(
                    workflow_id=workflow_id, task_id=task_id
                )
                output = {"status": "closed"}

            elif action == "navigate":
                url = inputs.get("url")
                timeout = inputs.get("timeout_ms", 30000.0)
                if not url:
                    raise ValueError("URL is required for navigation.")
                logs.append(f"Navigating to {url}...")
                res = await self.controller.navigate(
                    url,
                    timeout_ms=timeout,
                    workflow_id=workflow_id,
                    task_id=task_id,
                )
                output = res.data
                await self._emit_live_frame(
                    "open_url", str(url), reason=f"Navigated to {url}"
                )

            elif action == "extract_content":
                include_html = inputs.get("include_html", False)
                logs.append(f"Extracting content (include_html={include_html})...")
                res = await self.controller.extract_content(
                    include_html=include_html,
                    workflow_id=workflow_id,
                    task_id=task_id,
                )
                output = res.data

            elif action == "interact":
                selector = inputs.get("selector")
                interaction_action = (
                    inputs.get("interaction_action")
                    or inputs.get("action_type")
                    or "click"
                )
                value = inputs.get("value")
                timeout = inputs.get("timeout_ms", 10000.0)

                if not selector or not interaction_action:
                    raise ValueError(
                        "selector and interaction_action are required for interaction."
                    )

                logs.append(
                    f"Interacting with {selector} (action={interaction_action})..."
                )
                res = await self.controller.interact(
                    selector=selector,
                    action=interaction_action,
                    value=value,
                    timeout_ms=timeout,
                    workflow_id=workflow_id,
                    task_id=task_id,
                )
                output = res.data
                await self._emit_live_frame(
                    interaction_action,
                    str(selector),
                    reason=f"Executed {interaction_action} on {selector}",
                    value=value,
                    selector=selector,
                )

            elif action in ("capture_screenshot", "screenshot"):
                output_path = inputs.get("output_path")
                full_page = inputs.get("full_page", False)
                clip = inputs.get("clip")
                image_type = inputs.get("image_type", "png")
                quality = inputs.get("quality")
                logs.append(f"Capturing screenshot (full_page={full_page})...")
                res = await self.controller.capture_screenshot(
                    output_path=output_path,
                    full_page=full_page,
                    clip=clip,
                    image_type=image_type,
                    quality=quality,
                    workflow_id=workflow_id,
                    task_id=task_id,
                )
                output = res.data

            elif action == "typed_action" or action in {
                "open_url",
                "click",
                "type",
                "select",
                "check",
                "upload_file",
                "press_key",
                "wait_for",
                "extract_text",
                "switch_tab",
                "handle_frame",
            }:
                from shared.contracts.browser_actions import (
                    BrowserActionRequest,
                    get_action_risk_level,
                )

                from app.core.config import settings
                from app.tools.browser.dom import DOMAutomation

                if not settings.DOM_BROWSER_ENABLED and not inputs.get(
                    "enable_dom_browser", False
                ):
                    raise ValueError(
                        "Typed DOM browser actions are disabled (DOM_BROWSER_ENABLED=False)."
                    )
                if inputs.get("vision_fallback", False) and (
                    not settings.VISION_CONTROL_ENABLED
                    and not inputs.get("enable_vision_control", False)
                ):
                    raise ValueError(
                        "Vision fallback control is disabled (VISION_CONTROL_ENABLED=False)."
                    )

                payload = inputs.get("typed_request") or inputs
                req = BrowserActionRequest(**payload)
                risk = get_action_risk_level(req)

                pm = self.controller.permission_manager
                if pm is not None:
                    perm_res = pm.check_permission(
                        action=f"BrowserTypedAction: {req.action.value}",
                        permission_type=PermissionType.BROWSER_ACCESS,
                        context={
                            "workflow_id": str(workflow_id),
                            "task_id": str(task_id),
                            "risk_level": risk.value,
                            "url": req.url or "",
                        },
                        workflow_id=workflow_id,
                        task_id=task_id,
                    )
                    approved = (
                        await perm_res
                        if hasattr(perm_res, "__await__")
                        else bool(perm_res)
                    )
                    if not approved:
                        raise PermissionError(
                            f"Permission denied for typed browser action '{req.action.value}' (risk={risk.value})."
                        )

                if not self.controller.page:
                    await self.controller.start_session(
                        workflow_id=workflow_id,
                        task_id=task_id,
                        headless=inputs.get("headless", True),
                        persistent=inputs.get("persistent", False),
                    )
                if inputs.get("vision_fallback", False):
                    from app.tools.browser.vision_control import VisionFallbackExecutor

                    if not settings.VISION_CONTROL_ENABLED and not inputs.get(
                        "enable_vision_control", False
                    ):
                        raise ValueError(
                            "Vision fallback control is disabled (VISION_CONTROL_ENABLED=False)."
                        )
                    v_exec = VisionFallbackExecutor(
                        page=self.controller.page,
                        max_steps=int(inputs.get("max_steps", 10)),
                        timeout_seconds=float(inputs.get("timeout_seconds", 30.0)),
                        dry_run=bool(inputs.get("dry_run", False)),
                        proposer=inputs.get("proposer"),
                    )
                    step_log = await v_exec.execute_step(req)
                    output = step_log.model_dump()
                else:
                    dom = DOMAutomation(self.controller.page)
                    outcome = await dom.execute_typed_action(
                        req,
                        capture_observation=bool(
                            inputs.get("capture_observation", False)
                        ),
                    )
                    output = outcome.model_dump()
                    await self._emit_live_frame(
                        req.action.value,
                        (
                            req.url
                            or (
                                req.locator.label
                                or req.locator.name
                                or req.locator.text
                                or req.locator.css
                                or "element"
                            )
                            if req.locator
                            else (req.url or "page")
                        ),
                        reason=f"DOM-first {req.action.value}",
                        value=req.value,
                        selector=req.locator.css if req.locator else None,
                    )

            elif (
                action in ("agent_loop", "vision_loop", "run_goal", "see_think_act")
                or inputs.get("see_think_act")
                or inputs.get("goal")
            ):
                from app.tools.browser.agent_loop import BrowserAgentLoop

                goal = inputs.get("goal") or task.description
                max_steps = int(inputs.get("max_steps", 30))
                vision_model = inputs.get("vision_model")
                logs.append(
                    f"Running see-think-act BrowserAgentLoop for goal: '{goal}'"
                )
                loop = BrowserAgentLoop(
                    controller=self.controller,
                    vision_model=vision_model,
                    max_steps=max_steps,
                )
                report = await loop.run(
                    goal=goal,
                    workflow_id=workflow_id,
                    task_id=task_id,
                )
                output = {
                    "goal": report.goal,
                    "status": report.status,
                    "total_steps": report.total_steps,
                    "what_it_did": report.actions_taken,
                    "actions_taken": report.actions_taken,
                    "what_the_last_screenshot_shows": report.what_agent_sees_now,
                    "what_agent_sees_now": report.what_agent_sees_now,
                    "where_it_got_stuck": report.stuck_reason,
                    "stuck_reason": report.stuck_reason,
                    "final_screenshot_b64": report.final_screenshot_b64,
                    "final_screenshot_path": report.final_screenshot_path,
                    "message": report.message,
                }
                if not report.success:
                    return ExecutionResult(
                        task_id=task.task_id,
                        workflow_id=task.workflow_id,
                        success=False,
                        output=output,
                        error=TaskError(
                            error_code=report.status or "BROWSER_LOOP_STUCK",
                            error_message=report.stuck_reason or report.message,
                            is_recoverable=False,
                        ),
                        logs=logs
                        + [
                            f"Loop ended with status {report.status}: {report.stuck_reason or report.message}"
                        ],
                        metrics=ExecutionMetrics(
                            execution_time_ms=(time.time() - start_time) * 1000.0
                        ),
                    )

            else:
                raise ValueError(f"Unknown browser action: {action}")

            if res and not res.success:
                raise BrowserActionError(res.error)

            return ExecutionResult(
                task_id=task.task_id,
                workflow_id=task.workflow_id,
                success=True,
                output=output,
                logs=logs,
                metrics=ExecutionMetrics(
                    execution_time_ms=(time.time() - start_time) * 1000.0
                ),
            )

        except Exception as e:
            logger.error(f"BrowserAdapter execution failed: {e}")
            logs.append(f"Error: {e}")
            return ExecutionResult(
                task_id=task.task_id,
                workflow_id=task.workflow_id,
                success=False,
                error=TaskError(error_code="BROWSER_ERROR", error_message=str(e)),
                logs=logs,
                metrics=ExecutionMetrics(
                    execution_time_ms=(time.time() - start_time) * 1000.0
                ),
            )


class BrowserTool:
    """
    Deprecated: Kept for backward compatibility with existing tests.
    Use BrowserAdapter or BrowserController instead.
    """

    def __init__(self, permission_checker=None):
        self.permission_checker = permission_checker
        # If a custom legacy permission_checker is provided,
        # do not bind default PermissionManager
        self.controller = BrowserController(
            permission_manager=False if permission_checker else None
        )

    def _check_permission(self, permission: PermissionType) -> None:
        if self.permission_checker and not self.permission_checker(permission):
            raise PermissionError(
                f"Action denied: Missing {permission.value} permission."
            )

    async def start_session(self) -> None:
        self._check_permission(PermissionType.BROWSER_ACCESS)
        res = await self.controller.start_session(headless=True, persistent=False)
        if not res.success:
            raise RuntimeError(res.error)

    async def close_session(self) -> None:
        res = await self.controller.close_session()
        if not res.success:
            raise RuntimeError(res.error)

    async def navigate(self, url: str) -> bool:
        self._check_permission(PermissionType.INTERNET)
        res = await self.controller.navigate(url)
        if not res.success:
            return False
        return True

    async def extract_content(self, include_html: bool = False) -> str:
        res = await self.controller.extract_content(include_html=include_html)
        if not res.success:
            return ""
        return res.data.get("content", "")

    async def interact(self, selector: str, action: str, value: str = None) -> bool:
        res = await self.controller.interact(
            selector=selector, action=action, value=value
        )
        return res.success

    async def capture_screenshot(
        self,
        output_path: Optional[str] = None,
        full_page: bool = False,
        clip: Optional[dict] = None,
        image_type: str = "png",
        quality: Optional[int] = None,
    ) -> bytes:
        self._check_permission(PermissionType.BROWSER_ACCESS)
        res = await self.controller.capture_screenshot(
            output_path=output_path,
            full_page=full_page,
            clip=clip,
            image_type=image_type,
            quality=quality,
        )
        if not res.success:
            raise RuntimeError(res.error)
        return res.data["screenshot_bytes"]


# Export alias so both BrowserToolAdapter and BrowserAdapter can be imported interchangeably
BrowserToolAdapter = BrowserAdapter
