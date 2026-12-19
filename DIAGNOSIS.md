# PHASE 0: DIAGNOSIS.md (Read-Only End-to-End Audit)

**Target Flow:** `"fill this registration form"` (UI request $\rightarrow$ clarification $\rightarrow$ planner $\rightarrow$ permission $\rightarrow$ orchestrator $\rightarrow$ worker $\rightarrow$ browser adapter $\rightarrow$ result).  
**Method:** Read-only codebase inspection (`file:line`) + in-memory `PlannerAgent.process_request()` trace. No code modified; no live experiments run.

---

## End-to-End Trace of `"fill this registration form"`

1. **Input `"fill this registration form"`:** `PlannerAgent.process_request()` returns `status: "clarifying"`, `reply: "Could you clarify the main goal of your request? I need to know what kind of action to take."`, `plan: None`. Execution **stops immediately at clarification**.
2. **Input with URL + field (`"open http://127.0.0.1:8000/register and fill the registration form with name Alice"`):** Returns `status: "ready"` with 3 tasks, **none of which fill a form**:
   - Task 1 (`PHASE`): `"Phase 1: Browser Automation & Interaction"`
   - Task 2 (`LEAF`): `required_tool="browser_extension"`, `inputs={"action": "navigate", "url": "http://127.0.0.1:8000/register"}`
   - Task 3 (`LEAF`): `required_tool="browser_extension"`, `inputs={"action": "extract_content", "include_html": false}` (`"Verify & Extract Search Results"`)
   It routes to `browser_extension` (not Playwright `browser_automation`) and uses a hard-coded search-extraction template (`navigate` + `extract_content`) with zero `fill`, `click`, or `submit` steps.

---

## Detailed Findings (Items 1–8)

### 1. What the Planner Produces for Form Tasks
- `backend/app/planner/decomposer.py:901, 1039–1075`: Only has a specialized form template for **GitHub issues** (`Submit GitHub issue form`). Generic registration/signup/login forms are not modeled.
- `backend/app/agents/planner/agent.py`: Without an explicit URL, `"fill this registration form"` fails intent matching and triggers `clarifying`. With a URL, it falls back to the generic browser search template (`navigate` + `extract_content`) with `required_tool="browser_extension"`.

### 2. Browser Task Registration & Playwright Adapter Reachability
- `backend/app/tools/browser/interface.py:19–54`: `register_browser_capability()` registers `Tool(name="browser_automation", adapter="browser_adapter")`, `Capability(name="web_searcher")`, and `BrowserAdapter` on `worker_agent`.
- `backend/app/planner/llm_planner.py:110–112`: The **only** call site of `register_browser_capability()` in `backend/app/` is inside `llm_planner.py` (when building an isolated `ToolRegistry` for planner catalog lookup).
- `backend/app/main.py:111` & `backend/app/runtime/kernel.py:50`: Default FastAPI startup does **not** call `register_browser_capability()`, and `TaskDecomposer` emits `required_tool="browser_extension"` instead of `"browser_automation"`. Thus, browser tasks do not reach `BrowserAdapter` / Playwright by default.

### 3. Approval Waits, UI Delivery & the 30 s Timeout Bug
- `backend/app/core/permissions/manager.py:34–123` (`AwaitablePermissionCheck`): When a workflow/task awaits permission (`MEDIUM`/`HIGH`/`CRITICAL`), `_wait()` polls `self.manager.requests.get(self.request_id)` every `0.1 s` until status becomes `GRANTED`/`APPROVED` or `REJECTED`/`EXPIRED`, or until `elapsed >= self.timeout_seconds` (defaults to **`30.0 s`** at `L47, L549, L615`).
- `backend/app/api/endpoints/permissions.py:7, 87–104`: `POST /api/v1/permissions/{request_id}/approve` calls `get_permission_manager().approve_permission(request_id)`, mutating `req.status = PermissionStatus.APPROVED`.
- `frontend/src/services/permissionService.ts:6–34` & `frontend/src/pages/PermissionsPage.tsx`: The UI fetches `/api/v1/permissions/pending` and posts `/approve` or `/reject`.
- **Root Cause of the 30 s Timeouts in Failing Tests:** In `snapshot_pytest.log` (e.g., `test_permission_approval_flow_allows_execution`, `test_permission_required_and_approved`), tests or headless runs have no UI client approving the `PENDING` request within 30 s (or instantiate a separate `PermissionManager` rather than the singleton), causing `AwaitablePermissionCheck` to spin for 30 s and emit `PERMISSION_REJECTED` (`"Request timed out"`). Also, `backend/app/core/permissions.py:22–169` is a separate legacy `PermissionManager` class without `AwaitablePermissionCheck`.

### 4. Known Path-With-Spaces Truncation Bug in Task Decomposer
- `backend/app/planner/decomposer.py:754`:
  ```python
  m = re.search(r"\b([a-zA-Z]):([\\/][^ \t\n\r\"']*)?", goal)
  ```
  The character class `[^ \t\n\r\"']*` stops at the first space (` `), truncating any Windows path containing spaces (e.g., `D:\My Folder\report.pdf` $\rightarrow$ `D:\My\`).

### 5. Existing Playwright Actions Today
- **Implemented in `backend/app/tools/browser/dom.py`:** `inspect_element` (`L88`), `click_element` (`L116`), `fill_element` (`L133`), `extract_text` (`L148`) — all CSS/Playwright locator strings via `_get_locator` (`L69`), no accessibility-role/label/placeholder priority.
- **Implemented in `backend/app/tools/browser/controller.py`:** `start_session` (`L207`), `close_session` (`L295`), `navigate` (`L577`), `extract_content` (`L624`), `interact` (`L652` supporting `"click"`, `"fill"`, `"type"`, `"hover"`, `"scroll"`), `capture_screenshot` (`L704`), `detect_human_handoff_wall` (`L374`), `handle_human_handoff` (`L471`).
- **Missing:** `select` (dropdowns), `check` (checkboxes/radios), `upload_file`, `press_key`, `wait_for`, `switch_tab`, `handle_frame` (iframes), and postcondition verification.

### 6. Screenshots, Vision & Agent Loop
- `backend/app/tools/browser/controller.py:704–757`: `capture_screenshot()` saves PNGs and returns base64/path; `_animate_cursor()` (`L333–351`) injects a DOM cursor ring into the page (`setTimeout(() => ring.remove(), 480)` at `L108`).
- `backend/app/tools/browser/agent_loop.py:141–730`: `BrowserAgentLoop` implements `observe` (`L160`, screenshot + DOM), `decide` (`L268`, Gemini Vision `L351` / OpenAI Vision `L419` / heuristic fallback `L465`), `act` (`L526`, Playwright `page.click` / `page.fill`), and `stream_step` (`L592`). Not wired into the default `PlannerAgent` $\rightarrow$ `WorkerAgent` pipeline.
- `backend/app/llm/vision_client.py`: Unified Gemini/Ollama vision client with Tesseract OCR fallback.

### 7. Memory Subsystem
- **SQLite (`backend/app/models/memory.py:12–17`):** Only **one** table exists: `conversation_memories` (`ConversationMemoryModel`), storing conversation turns via `SQLAlchemyMemoryStorage` (`backend/app/memory/storage.py:167`).
- **Vector Store (`backend/app/memory/vector_db.py:51–266`):** **FAISS is NOT used** in `vector_db.py`. It uses `InMemoryVectorStoreProvider` (a Python `dict` + `_cosine_similarity` loop at `L14–26, L168`) and `DeterministicHashEmbeddingProvider` (128-dim MD5 n-gram hashing at `L51–90`), meaning vectors are volatile in-memory only.
- **Missing:** Episodic run/fix memory, user-approved profile memory, procedural per-site flows, and sensitive-field blocklist enforcement.

### 8. What the Dashboard Streams Today
- `backend/app/services/notification_service.py:12–265` & `backend/app/api/endpoints/notifications.py:12–27`: Streams `EventBus` lifecycle notifications (`WORKFLOW_STARTED`, `PERMISSION_REQUESTED`, `TASK_COMPLETED`, `TASK_FAILED`, `HEALING_STARTED`, `TASK_RETRIED`, etc.) over `/api/v1/notifications/ws`.
- `backend/app/api/endpoints/dashboard.py:12–48`: REST endpoints for `/stats`, `/workflows`, `/workflows/{id}`, `/events`.
- `frontend/src/pages/ExecutionPage.tsx:20–30`: Polls logs/timers with `setInterval`.
- **Missing:** No live browser viewport stream (CDP screencast or screenshot frames), no dashboard-layer virtual cursor/highlight box, no Pause/Step/Resume/Speed controls, and no screenshot-backed approval card.

---

## Ranked Summary: What Works, What Is Broken & Likely Causes

| Rank | Status | Component / Problem | Likely Cause |
| :---: | :---: | :--- | :--- |
| **1** | **Broken** | Planner stops at clarification for `"fill this registration form"`, and even with a URL emits `browser_extension` + `extract_content` instead of form actions | `TaskDecomposer` lacks generic form-action decomposition; `browser_automation` is not the default target tool (`decomposer.py`) |
| **2** | **Broken** | `BrowserAdapter` (Playwright) is not registered on `WorkerAgent` at FastAPI startup | `register_browser_capability()` is only called inside `llm_planner.py:110–112`, not in `main.py` / runtime bootstrap |
| **3** | **Broken** | Playwright lacks `select`, `check`, `upload_file`, `press_key`, `wait_for`, `switch_tab`, `handle_frame`, role/label locators, and postcondition checks | `dom.py` / `controller.py` only implement basic `click`, `fill`, `hover`, `scroll`, `extract_text` |
| **4** | **Broken** | 30 s permission approval timeouts hang/fail workflows when UI is absent or mismatched | `AwaitablePermissionCheck` (`permissions/manager.py:34–123`) polls for 30 s; legacy `permissions.py` also coexists |
| **5** | **Broken** | Paths with spaces truncated by task decomposer | Regex `[^ \t\n\r\"']*` in `decomposer.py:754` stops at spaces |
| **6** | **Partial** | Memory is volatile in-memory hashing; no FAISS index, no profile/episodic/procedural memory, no PII blocklist | `vector_db.py:51, 168` uses `InMemoryVectorStoreProvider` + MD5 hash; `models/memory.py` only has `conversation_memories` |
| **7** | **Partial** | Dashboard streams text notifications only; no live browser view, Pause/Step/Takeover controls, or target-highlighted approval card | `notification_service.py` only forwards `EventBus` text events over `/ws` |
| **8** | **Works** | Core Playwright session, `navigate`, `click`, `fill`, `capture_screenshot`, `BrowserAgentLoop`, `VisionClient`, and 5-stage self-healing pipeline | Implemented and verified in `controller.py`, `agent_loop.py`, `vision_client.py`, and `healing/` |

---

**Stopping after Phase 0.** Waiting for your approval to create the new branch from `fix/ppt-research-vision` and start **Phase 1: Reliable DOM-First Browser Automation**.
