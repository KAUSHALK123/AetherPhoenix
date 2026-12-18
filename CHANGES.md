# CHANGES.md — `feature/browser-automation-engine`

All existing files were left untouched except for the two minimal, config-flagged additions below so default (`BROWSER_ENGINE_V2_ENABLED=False`) behaviour remains 100% identical to before.

## Modified Existing Files
1. `backend/app/core/config.py`:
   - Added `BROWSER_ENGINE_V2_ENABLED: bool = False`
   - Added `BROWSER_LLM_FALLBACK_ENABLED: bool = False`
2. `backend/app/agents/worker/agent.py`:
   - Behind `settings.BROWSER_ENGINE_V2_ENABLED`, routes `BrowserAdapter` / `browser_adapter` / `browser_automation` to `browser_engine.worker_bridge.BrowserEngineWorkerAdapter`. When `BROWSER_ENGINE_V2_ENABLED=False` (default), the legacy `app.tools.browser.interface.BrowserAdapter` is used unchanged.
3. `README.md`:
   - Documented how to enable `browser_engine/` via `BROWSER_ENGINE_V2_ENABLED=true` and how to switch back in one command (`BROWSER_ENGINE_V2_ENABLED=false`).

## Added Files / Folders
- `browser_engine/` (`__init__.py`, `models.py`, `snapshot.py`, `adapter.py`, `recovery.py`, `verifier.py`, `llm_fallback.py`, `worker_bridge.py`)
- `docs/browser-failure-analysis.md`
- `docs/browser-engine-comparison.md`
- `docs/browser-benchmark.md`
- `tests/browser_engine/test_browser_engine_suite.py`
- `CHANGES.md`
