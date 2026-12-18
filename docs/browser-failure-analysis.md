# Browser Automation Failure Analysis (Phase 1)

**Branch:** `feature/browser-automation-engine`  
**Scope:** Read-only architecture mapping and live reproduction of browser task failures in AetherPhoenix (`Planner -> Worker -> Supervisor -> Healing`).

---

## 1. Current Architecture Mapping

| Stage | Component | File & Line(s) | Current Behaviour for Browser Tasks |
| :--- | :--- | :--- | :--- |
| **Planner** | `TaskDecompositionEngine` | `backend/app/planner/decomposer.py` (`L20`, `L822`, `L1129–1340`) | Keyword-based routing. Browser goals route to `_decompose_browser_goal`, emitting `required_tool="browser_extension"` with only `navigate` + `extract_content` (or hardcoded YouTube selectors). Goals containing words like `"file"` misroute to `_decompose_filesystem_goal` (`file_explorer`). |
| **Worker** | `WorkerAgent` & `WorkerTaskExecutor` | `backend/app/agents/worker/agent.py` (`L301–324`), `executor.py` (`L30–120`) | Resolves `browser_automation` / `browser_adapter` $\to$ `BrowserAdapter` and `browser_extension` $\to$ `BrowserExtensionAdapter`. Executes single-shot `task.inputs["action"]` calls. |
| **Browser Tool** | `BrowserAdapter`, `DOMAutomation`, `BrowserAgentLoop` | `backend/app/tools/browser/interface.py` (`L57–440`), `dom.py` (`L65–120`), `agent_loop.py` (`L132–150`) | `DOM_BROWSER_ENABLED=False` by default (`config.py:L97`). Typed DOM actions raise `ValueError` unless enabled. `BrowserAgentLoop` is a vision/LLM loop (`decider` / `vision_model`) and does not auto-start a page or provide deterministic a11y-tree refs. |
| **Supervisor** | `SupervisorAgent` & `OutputValidationService` | `backend/app/agents/supervisor/agent.py` (`L27–78`) | Validates generic `ExecutionResult` (`exit_code == 0`, `Schema`, `FileExists`). Does not enforce browser post-conditions (URL, title, element/text present, file downloaded) by default. |
| **Healing** | `SelfHealingLoop` & `RecoveryPlanner` | `backend/app/agents/healing/self_healing_loop.py`, `recovery_planner.py` | `BrowserAgentLoop` failures return `is_recoverable=False` (`interface.py:L433`), bypassing Healing. `BrowserExtensionAdapter` connection errors are classified as `PERMISSION` (nonrecoverable). No deterministic browser recovery (cookie/popup dismissal, alternative locators `role/name -> text -> CSS`, re-snapshot, scroll-into-view, tab recovery). |

---

## 2. Reproduced Failing Tasks (Exact Failure Points)

1. **Failure 1 — Multi-Step Goal Misrouting & Extension Dependency (`"search machine learning, open the result, fill the form, download the file"`):**
   - **Observed Output:** `TaskDecompositionEngine.decompose_goal` decomposed the goal into 4 `file_explorer` tasks (`Phase 1: Filesystem Management`, `list_files`, `create_folder`, `move_file`) because `"file"` matched `_decompose_filesystem_goal` before `_decompose_browser_goal`. When executed against `BrowserExtensionAdapter`, it failed immediately with `BROWSER_EXTENSION_ERROR: Unsupported browser extension action: 'list_files'`.
   - **Even on explicit browser goals:** `_decompose_browser_goal` emits `required_tool="browser_extension"` with only `navigate` + `extract_content`, dropping result clicking, form filling, and downloading.

2. **Failure 2 — Typed DOM Actions Disabled by Default (`BrowserAdapter` `click`):**
   - **Observed Output:** Executing `BrowserAdapter.execute` with `action="click"` and `locator={"css": "#submit-btn"}` under default settings failed immediately with:
     `BROWSER_ERROR: Typed DOM browser actions are disabled (DOM_BROWSER_ENABLED=False).`
   - **Missing Capabilities in `DOMAutomation` (`dom.py`):** No accessibility-tree snapshot with element refs, no `download` handler, no `handle_dialog` (`alert`/`confirm`/`prompt`), and no cookie/popup auto-dismissal.

3. **Failure 3 — Autonomous Loop Stops Without Page or Vision LLM (`BrowserAdapter` `agent_loop`):**
   - **Observed Output:** Executing `BrowserAdapter.execute` with `action="agent_loop"` failed on step 1 with:
     `FAILED: Execution error on step 1: Cannot observe: browser page is not active.` and `is_recoverable=False` (`agent_loop.py:L169`, `interface.py:L433`).
   - Because `is_recoverable=False`, `SupervisorAgent` / `SelfHealingLoop` cannot recover, and `BrowserAgentLoop` has no deterministic accessibility-tree mode when LLM/vision is disabled.

---

## 3. Root-Cause Summary

1. **Planner gap:** `TaskDecompositionEngine` lacks a general multi-step browser plan / engine delegation and misroutes goals containing `"file"`/`"download"`.
2. **Engine gap:** `BrowserAdapter` defaults to `DOM_BROWSER_ENABLED=False`, lacks a deterministic accessibility-tree snapshot + element-ref (`ref`) loop, and lacks `download` + `handle_dialog` primitives.
3. **Healing gap:** `BrowserAgentLoop` marks failures `is_recoverable=False`, and `SelfHealingLoop` has no deterministic browser remediation (popup dismissal, `role/name -> text -> CSS` fallback, scroll-into-view, network-idle wait, tab recovery).
4. **Supervisor gap:** Post-condition verification (URL/title/element/text/download) is not wired for general browser DAG nodes.
