# CHANGES.md — `feature/browser-automation-engine`

All existing files were left untouched except for minimal, config-flagged additions below so default (`BROWSER_ENGINE_V2_ENABLED=False`) behaviour remains preserved.

## Modified Existing Files
1. `backend/app/core/config.py`:
   - Added `BROWSER_ENGINE_V2_ENABLED: bool = False`
   - Added `BROWSER_LLM_FALLBACK_ENABLED: bool = False`
   - Added `BROWSER_LLM_PLANNER_ENABLED: bool = False`
2. `backend/app/agents/worker/agent.py`:
   - Behind `settings.BROWSER_ENGINE_V2_ENABLED`, routes `BrowserAdapter` / `browser_adapter` / `browser_automation` to `browser_engine.worker_bridge.BrowserEngineWorkerAdapter`.
3. `backend/app/planner/decomposer.py`:
   - Behind `settings.BROWSER_ENGINE_V2_ENABLED`, strips follow-up wrappers, routes browser/login/form/download goals to `_decompose_browser_goal`, and delegates step planning to `browser_engine.planner.BrowserStepPlanner` (`required_tool="browser_automation"`).
4. `backend/app/api/endpoints/live_agent.py`:
   - Added optional `goal` and `steps` fields to `RunBrowserRequest`. Behind `settings.BROWSER_ENGINE_V2_ENABLED`, `/api/v1/live-agent/run-browser` runs `browser_engine.run_browser_plan`, streams frames, and triggers `enter_takeover` / `AUTH_REQUIRED` on sign-in pages.
5. `frontend/src/store/chatStore.ts`:
   - Replaced synthetic `req-` fallback IDs with `local-req-` to prevent `404` calls to `/api/v1/permissions/{id}/approve`.
   - Uses `request('/api/v1/live-agent/run-browser', ...)` (targeting FastAPI `:8000` instead of Vite `:5173`), skips external `window.open` for `browser_automation` v2 plans, and renders real `AUTH_REQUIRED` / `FAILED` / `COMPLETED` results.
6. `README.md`:
   - Documented how to enable `browser_engine/` (`BROWSER_ENGINE_V2_ENABLED=true`, optional `BROWSER_LLM_PLANNER_ENABLED=true` / `BROWSER_LLM_FALLBACK_ENABLED=true`) and how to switch back in one command (`BROWSER_ENGINE_V2_ENABLED=false`).

## Added Files / Folders
- `browser_engine/` (`__init__.py`, `models.py`, `snapshot.py`, `adapter.py`, `auth_guard.py`, `planner.py`, `recovery.py`, `verifier.py`, `llm_fallback.py`, `worker_bridge.py`)
- `docs/browser-failure-analysis.md`
- `docs/browser-engine-comparison.md`
- `docs/browser-benchmark.md`
- `tests/browser_engine/test_browser_engine_suite.py`
- `CHANGES.md`
