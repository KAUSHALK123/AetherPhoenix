import time
from typing import Any, Optional

from shared.contracts.execution import ExecutionMetrics, ExecutionResult, TaskError
from shared.contracts.task import Task

from browser_engine.adapter import BrowserAdapter
from browser_engine.llm_fallback import LLMFallbackPlanner
from browser_engine.models import LLMFallbackConfig, PostCondition
from browser_engine.recovery import execute_with_recovery
from browser_engine.verifier import verify_postconditions


class BrowserEngineWorkerAdapter:
    """
    Bridges AetherPhoenix DAG Worker tasks (`Task`) to `browser_engine.BrowserAdapter`
    with deterministic recovery and Supervisor post-condition verification.
    Compatible with `BaseToolAdapter.execute(task) -> ExecutionResult`.
    """

    def __init__(
        self,
        adapter: Optional[BrowserAdapter] = None,
        llm_config: Optional[LLMFallbackConfig] = None,
    ) -> None:
        self.adapter = adapter or BrowserAdapter(headless=True)
        self.llm_config = llm_config or LLMFallbackConfig(enabled=False)
        self.llm_fallback = (
            LLMFallbackPlanner(self.llm_config) if self.llm_config.enabled else None
        )

    async def execute(self, task: Task) -> ExecutionResult:
        start_time = time.time()
        inputs = getattr(task, "inputs", {}) or getattr(task, "input_parameters", {}) or {}
        action = (inputs.get("action") or "open").lower()
        target = inputs.get("target") or inputs.get("selector") or inputs.get("locator")
        goal = inputs.get("goal") or task.description

        async def _run_action():
            if action in ("open", "navigate", "open_url"):
                return await self.adapter.open(
                    url=str(inputs["url"]),
                    wait_until=inputs.get("wait_until", "domcontentloaded"),
                    timeout_ms=int(inputs.get("timeout_ms", 30000)),
                )
            if action == "snapshot":
                snap = await self.adapter.snapshot()
                from browser_engine.models import BrowserStepResult
                return BrowserStepResult(
                    success=True,
                    action="snapshot",
                    url=snap.url,
                    title=snap.title,
                    data=snap.model_dump(),
                    strategy_used="aria_snapshot",
                )
            if action == "click":
                return await self.adapter.click(target, frame_selector=inputs.get("frame_selector"))
            if action in ("type", "fill"):
                return await self.adapter.type(
                    target,
                    str(inputs.get("text") or inputs.get("value") or ""),
                    clear=bool(inputs.get("clear", True)),
                    frame_selector=inputs.get("frame_selector"),
                )
            if action == "select":
                return await self.adapter.select(
                    target,
                    value=inputs.get("value"),
                    label=inputs.get("label"),
                    index=inputs.get("index"),
                    frame_selector=inputs.get("frame_selector"),
                )
            if action in ("press", "press_key"):
                return await self.adapter.press(str(inputs["key"]), target=target)
            if action == "scroll":
                return await self.adapter.scroll(
                    direction=str(inputs.get("direction", "down")),
                    amount=int(inputs.get("amount", 500)),
                    target=target,
                )
            if action == "wait_for":
                return await self.adapter.wait_for(
                    selector=inputs.get("selector"),
                    text=inputs.get("text"),
                    url_contains=inputs.get("url_contains"),
                    load_state=inputs.get("load_state"),
                    timeout_ms=int(inputs.get("timeout_ms", 10000)),
                )
            if action == "switch_tab":
                return await self.adapter.switch_tab(
                    index=inputs.get("index"),
                    url_contains=inputs.get("url_contains"),
                    title_contains=inputs.get("title_contains"),
                )
            if action == "download":
                return await self.adapter.download(
                    trigger_target=target,
                    save_dir=inputs.get("save_dir"),
                    timeout_ms=int(inputs.get("timeout_ms", 15000)),
                )
            if action in ("upload", "upload_file"):
                return await self.adapter.upload(
                    target,
                    inputs["file_paths"],
                    frame_selector=inputs.get("frame_selector"),
                )
            if action in ("screenshot", "capture_screenshot"):
                return await self.adapter.screenshot(
                    path=inputs.get("path"), full_page=bool(inputs.get("full_page", False))
                )
            if action in ("extract_text", "extract_content"):
                return await self.adapter.extract_text(
                    target=target, frame_selector=inputs.get("frame_selector")
                )
            if action == "handle_dialog":
                return await self.adapter.handle_dialog(
                    action=str(inputs.get("dialog_action", "accept")),
                    prompt_text=inputs.get("prompt_text"),
                )
            raise ValueError(f"Unsupported browser_engine action: {action}")

        step_res = await execute_with_recovery(
            self.adapter,
            _run_action,
            target=target,
            goal=goal,
            llm_fallback=self.llm_fallback,
            llm_config=self.llm_config,
        )

        # Optional Supervisor post-condition check
        post_cond_raw = inputs.get("post_condition")
        if step_res.success and post_cond_raw:
            cond = PostCondition(**post_cond_raw)
            ok, msg = await verify_postconditions(self.adapter, cond)
            if not ok:
                step_res.success = False
                step_res.error = msg
                step_res.error_code = "POSTCONDITION_FAILED"

        duration_ms = (time.time() - start_time) * 1000.0
        if step_res.success:
            return ExecutionResult(
                task_id=task.task_id,
                workflow_id=task.workflow_id,
                success=True,
                output=step_res.model_dump(),
                logs=[f"browser_engine.{action} succeeded ({step_res.strategy_used})"],
                metrics=ExecutionMetrics(execution_time_ms=duration_ms, exit_code=0),
            )

        return ExecutionResult(
            task_id=task.task_id,
            workflow_id=task.workflow_id,
            success=False,
            output=step_res.model_dump(),
            error=TaskError(
                error_code=step_res.error_code or "BROWSER_ACTION_FAILED",
                error_message=step_res.error or "Browser action failed",
                is_recoverable=True,
            ),
            logs=[f"browser_engine.{action} failed after {step_res.attempts} attempts: {step_res.error}"],
            metrics=ExecutionMetrics(execution_time_ms=duration_ms, exit_code=1),
        )
