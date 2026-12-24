# AetherPhoenix Architecture Notes (`feature/llm-planner-overlay-forms`)

This document summarizes the verified architecture of **AetherPhoenix** (`shared/contracts/`, `backend/app/agents/`, `backend/app/engine/`, `backend/app/tools/`, and `browser_engine/`) prior to implementing Fix 1–3.

---

## 1. High-Level Control Loop

`User Prompt` -> **`PlannerAgent`** (`PlannerOutput` DAG JSON) -> **`Orchestrator`** (`WorkflowEngine` DAG scheduler) -> **`WorkerAgent`** (`BaseToolAdapter.execute(Task)` -> `ExecutionResult`) -> **`SupervisorAgent`** (`SupervisorValidation` checks + `FailureDetectorService`) -> **`HealingAgent`** / **`RetryEngine`** (on failure -> recovery strategy / `PlannerFeedbackLoop`).

Key orchestration loop (`backend/app/engine/orchestrator.py`):
1. Schedules ready leaf tasks from `TaskDecompositionPlan` / `PlannerOutput`.
2. Calls `await self.worker.execute(t)` -> `ExecutionResult`.
3. Validates output via `await self.supervisor.execute(t, result=res, state=state)` -> `SupervisorValidation`.
4. On `FAILED`, asks `SupervisorAgent` whether controlled retry is permitted; if retries are exhausted within `K_max`, invokes `self.healing.execute(t, result=res, state=state)` and feeds `PlannerFeedback` into `PlannerFeedbackLoop`.

---

## 2. Planner Contracts & Pipeline (`shared/contracts/planner.py`, `shared/contracts/task.py`, `backend/app/agents/planner/agent.py`)

### Input / Chat Envelope
- **`PlannerRequest`**: `session_id: str`, `message: str`, `context: dict | None`, `feedback: PlannerFeedback | None`.
- **`PlannerResponse`**: `session_id: str`, `status: str` (`'clarifying' | 'planning' | 'ready' | 'chat' | 'error'`), `reply: str | None` (clarification text, chat reply, or serialized `PlannerOutput` JSON), `action: str | None`, `options: list[str] | None`.

### Rule-Based Planner Pipeline (`PlannerAgent.process_request`)
1. `RequirementAnalyzer.analyze_request` -> `UserRequirement` (`intent`, `requirements`, `constraints`, `category`)
2. `ClarificationEngine.evaluate_requirement` -> `ClarificationResult` (`needs_clarification`, `question`, `missing_fields`, `options`)
3. `GoalExtractionEngine.extract_goals` -> `GoalExtractionResult` (`primary_goal`, `goal_count`, `confidence_score`)
4. `TaskDecompositionEngine.decompose_goal` -> `TaskDecompositionPlan` (`workflow_id`, `goal`, `tasks`, `dependency_graph`, `task_hierarchy`, `execution_order`, `estimated_total_duration_seconds`, `unsupported_capabilities`)
5. `CapabilityDiscoveryEngine`, `PriorityAssignmentEngine`, `PermissionDetectionEngine`, `RiskAnalysisEngine`, `ParallelTaskAnalyzer`.
6. Serializes **`PlannerOutput`** into `PlannerResponse.reply`.

### Existing Strict Plan Contract (`PlannerOutput`)
Every generated plan must satisfy these validators in `shared/contracts/planner.py`:
- `metadata: PlanMetadata` (`version: "1.0"`, `generated_at`, `planner_model`, `execution_mode`, `session_id`; extra fields allowed via `extra` / metadata)
- `workflow_spec: str`
- `tasks: list[Task]`, where each `Task` (`shared/contracts/task.py`) contains:
  - `task_id: UUID`, `parent_task_id: UUID | None`, `workflow_id: UUID`
  - `task_name: str`, `description: str`, `task_type: TaskType` (`PHASE | LEAF`)
  - `assigned_agent: str` (`"WorkerAgent"`)
  - `required_tool: str` (must be **non-empty** for `LEAF`, and **empty** `""` for `PHASE`)
  - `category: TaskCategory` (`BROWSER`, `WEB_RESEARCH`, `DESKTOP`, `TERMINAL`, `FILE_SYSTEM`, `VISION`, `OTHER`, etc.)
  - `priority: TaskPriority` (`LOW | MEDIUM | HIGH | CRITICAL`), `dependencies: list[UUID]`
  - `risk_level: str` (`"LOW"` etc.), `permissions: list[str]`, `expected_output: str`
  - `success_criteria: list[str]`, `failure_criteria: list[str]`, `inputs: dict[str, Any]` (`extra="allow"`)
- `dependency_graph: dict[UUID, list[UUID]]` — strictly **acyclic** (validated by `validate_acyclic_graph`) and referencing only `task_id`s in `tasks` (`validate_tasks_match_graph`).
- `estimated_time_seconds`, `risks`, `required_permissions`, `expected_outputs`, `confidence_score`, `execution_summary`, `parallel_groups`.

---

## 3. Worker Tool Interface (`backend/app/tools/registry.py`, `backend/app/tools/adapter.py`, `backend/app/agents/worker/agent.py`)

- **`Tool` (`shared/contracts/tool.py`)**: `tool_id`, `name`, `description`, `version`, `status: ToolState`, `health: ToolHealth`, `adapter`, `dependencies`, `required_permissions`.
- **`ToolRegistry` (`backend/app/tools/registry.py`)**: `register(tool, instance=None)`, `unregister`, `get`, `get_instance`, `list_all`, `list_by_state`, `update_state`, `update_health`.
- **`BaseToolAdapter` (`backend/app/tools/adapter.py`)**:
  ```python
  async def execute(self, task: Task) -> ExecutionResult
  ```
- **Worker Resolution (`WorkerAgent` in `backend/app/agents/worker/agent.py`)**: looks up the adapter instance or imports from `adapter_map` by `tool.adapter` / `tool.name` (`browser_adapter`, `browser_automation`, `web_research`, `terminal_tool`, etc.). When `BROWSER_ENGINE_V2_ENABLED=True`, `browser_adapter`/`browser_automation` routes to `browser_engine.worker_bridge.BrowserEngineWorkerAdapter`.
- **`ExecutionResult` (`shared/contracts/execution.py`)**: `execution_id`, `task_id`, `workflow_id`, `success: bool`, `output: dict[str, Any]`, `artifacts: list[Artifact]`, `metrics: ExecutionMetrics`, `logs: list[str]`, `error: TaskError | None`.

---

## 4. Supervisor Checks (`backend/app/agents/supervisor/agent.py`, `failure_detector.py`, `output_validator.py`)

`SupervisorAgent._execute_validation(task, result, state)` returns `SupervisorValidation`:
- Skips validation on `TaskType.PHASE` container tasks (`decision=PASSED`).
- Runs `self.validator.validate(task, result)` plus `FailureDetectorService.check_failure(task, result, state)`, merging concrete checks:
  - `worker_success`: `result.success`
  - `no_tool_error`: `not _is_tool_error(result)`
  - `expected_output_present`: checks concrete payload fields per category (e.g. `summary`/`chat_reply` + `sources` for `WEB_RESEARCH`, `stdout` for `TERMINAL`, `items` for `FILE_SYSTEM`, artifact file extensions for `PPT`/`PDF`)
  - `artifacts_valid_fs`: verifies every `Artifact.filepath` exists on disk and is non-zero bytes
  - `no_timeout`, `dependencies_ok`, `permissions_ok`, `tool_available`, `no_workflow_block`

---

## 5. Healing & Recovery (`backend/app/agents/healing/agent.py`, `recovery_planner.py`, `browser_engine/recovery.py`)

- `HealingAgent.execute` classifies failures (`RootCauseCategory`), picks a `RecoveryStrategyType` (`RETRY`, `RESTART_TOOL`, `WAIT`, `ALTERNATIVE_TOOL`, `ALTERNATIVE_PARAMS`, `ESCALATE`, `CANCEL_WORKFLOW`), and emits `HealingResult` (with optional `replacement_tasks`).
- In `browser_engine/recovery.py`, deterministic step recovery runs: `execute -> dismiss_overlays -> networkidle wait -> re-snapshot -> scroll/retry -> optional LLMFallbackPlanner`.

---

## 6. Observed Gaps Addressed by Fixes 1–3

1. **Rigid rule-based `RequirementAnalyzer` / `TaskDecompositionEngine`**: Fails on nuanced multi-step web goals, loses long prompts if titles truncate, and cannot dynamically inspect a live page or replan from observed page state.
2. **A11y-only perception misses custom/canvas widgets**: Needs Set-of-Marks numbered bounding-box screenshots mapped back to stable refs + vision fallback when DOM labels are absent.
3. **No standalone always-on-top overlay + CDP attach**: Users cannot monitor or confirm actions directly over any browser window without switching tabs.
4. **Form automation lacks tab confirmation, rich multi-widget field inventory (shadow DOM, iframes, custom dropdowns, date/file inputs), explicit preview/confidence mapping, and mandatory pre-submit gate.**
