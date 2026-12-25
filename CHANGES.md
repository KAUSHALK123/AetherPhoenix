# CHANGES.md — `feature/llm-planner-overlay-forms`

All existing files remain preserved behind config flags (`PLANNER_MODE="legacy"`, `BROWSER_ENGINE_V2_ENABLED=False`) so default behaviour stays unchanged.

## Modified Existing Files
1. `backend/app/core/config.py`:
   - Added `BROWSER_ENGINE_V2_ENABLED: bool = False`
   - Added `BROWSER_LLM_FALLBACK_ENABLED: bool = False`
   - Added `BROWSER_LLM_PLANNER_ENABLED: bool = False`
   - Added `PLANNER_MODE: str = "legacy"` (`"llm" | "legacy"` switch for Fix 1)
2. `backend/app/agents/worker/agent.py`:
   - Behind `settings.BROWSER_ENGINE_V2_ENABLED`, routes `BrowserAdapter` / `browser_adapter` / `browser_automation` to `browser_engine.worker_bridge.BrowserEngineWorkerAdapter`.
3. `browser_engine/adapter.py`:
   - Added optional `delay_ms` char-by-char visible typing support to `BrowserAdapter.type()` (default `0`, unchanged for legacy).
   - Extended `BrowserAdapter.scroll()` with scrollable-container wheel dispatch, `top`/`bottom`/`until_text` handling, and automatic `snapshot()` refresh.
3. `backend/app/agents/planner/agent.py`:
   - Preserves the full multi-turn `combined_message` (instead of the 80-char truncated `primary_goal.title`) when invoking `decompose_goal`, and wraps `Field: Value` follow-up replies with the prior goal so multi-turn form filling keeps its target URL.
   - Behind `settings.PLANNER_MODE == "llm"`, delegates `process_request` to `llm_planner.LLMPlanner`; `"legacy"` executes the exact rule-based pipeline unchanged.
4. `backend/app/planner/decomposer.py`:
   - Behind `settings.BROWSER_ENGINE_V2_ENABLED`, strips follow-up wrappers, preserves prior URL on key:value form follow-ups, routes browser/login/form/download goals to `_decompose_browser_goal`, and delegates step planning to `browser_engine.planner.BrowserStepPlanner` (`required_tool="browser_automation"`).
5. `backend/app/api/endpoints/live_agent.py`:
   - Added optional `goal` and `steps` fields to `RunBrowserRequest`. Behind `settings.BROWSER_ENGINE_V2_ENABLED`, `/api/v1/live-agent/run-browser` resets stale timeline/cursor/highlight state per run, runs `browser_engine.run_browser_plan`, streams frames, and triggers `enter_takeover` / `AUTH_REQUIRED` on sign-in pages.
6. `frontend/src/store/chatStore.ts`:
   - Replaced synthetic `req-` fallback IDs with `local-req-` to prevent `404` calls to `/api/v1/permissions/{id}/approve`.
   - Uses `request('/api/v1/live-agent/run-browser', ...)` (targeting FastAPI `:8000` instead of Vite `:5173`), skips external `window.open` for `browser_automation` v2 plans, and renders `AUTH_REQUIRED`, `INPUT_REQUIRED`, `FAILED`, and `COMPLETED` results.
7. `frontend/src/components/browser/LiveBrowserPanel.tsx`:
   - Prevents redundant `frameB64` / `state` / `timeline` re-renders on `700ms` polls to eliminate DOM flicker.
8. `frontend/src/types/planner.ts`:
   - Extended `BrowserAutomationData` `action` and `status` unions for `auth_required` / `input_required` and `AUTH_REQUIRED` / `INPUT_REQUIRED`.
9. `README.md`:
   - Added Fix 1 setup, `.env` variables (`PLANNER_MODE`, `LLM_PROVIDER`, `VOICE_STT_PROVIDER`), demo run commands, and one-command rollback to `PLANNER_MODE=legacy`.
   - Documented how to enable `browser_engine/` (`BROWSER_ENGINE_V2_ENABLED=true`, optional `BROWSER_LLM_PLANNER_ENABLED=true` / `BROWSER_LLM_FALLBACK_ENABLED=true`) and how to switch back in one command (`BROWSER_ENGINE_V2_ENABLED=false`).
10. `.gitignore`:
   - Ignored `forms/user_profile.json`, `*.user_profile.json`, and `.aetherphoenix_memory/` so reusable user profile data and persistent user memory are never committed.
11. `run_app.bat`:
   - Kept Options `[1..4]` unchanged and added Option `[5] Skydive Overlay Pill` to launch a throwaway CDP Chrome/Edge profile (`:9222`), the token-protected `api.server:app` (`:8765`), and the Electron floating pill (`Ctrl+Shift+Space` summon, `Ctrl+Shift+Esc` stop).

12. `api/server.py`, `overlay/index.html`, `overlay/renderer.js`:
   - Wired persistent `ContextManager`, `PersistentMemoryStore`, and `LLMScopeResolver`, plus `/clarify`, `/memory/control`, the 1-line `scopeBanner` (`Change it`), tappable `clarifyCard` options, and `Mem: ON/OFF` / `Forget` / `Clear Mem` controls; cleared `last_result` cleanly on `start_goal`.
13. `vision/live_overlay.py`, `vision/som.py`, `aetherphoenix/scope_resolver.py`, `browser_engine/snapshot.py`, `browser_engine/auth_guard.py`, `llm_planner/tool_catalog.py`, `llm_planner/providers.py`:
   - Replaced `innerHTML` with `replaceChildren()` + `createElementNS` for TrustedHTML CSP compliance on live YouTube/Google; added `yt-lockup-view-model` result extraction, `close_tab`/`go_back` native actions, `404`/`429` model rotation, Ollama `400` text fallback (`timeout_s=120`), `ScopeResolver` JSON/null coercion, `missing_ref` fast-fail, login-context guard in `auth_guard.py`, and compact planner prompt + `workflow_spec`/ref normalization.

## Added Files / Folders
- `browser_engine/` (`__init__.py`, `models.py`, `snapshot.py`, `adapter.py`, `auth_guard.py`, `planner.py`, `recovery.py`, `verifier.py`, `llm_fallback.py`, `worker_bridge.py`)
- `docs/browser-failure-analysis.md`
- `docs/browser-engine-comparison.md`
- `docs/browser-benchmark.md`
- `tests/browser_engine/test_browser_engine_suite.py`
- `docs/architecture-notes.md`
- `docs/fix1.md`
- `browser_engine/adapter.py` (`_resolve_and_act` refreshes `_last_snapshot` automatically when URL/tab changes)
- `llm_planner/` (`__init__.py`, `input_layer.py`, `providers.py` [incl. `GroqProvider` + `build_vision_provider`], `tool_catalog.py`, `safety.py`, `audit.py`, `planner.py`, `execution_controller.py`, `demo_fix1.py`)
- `vision/` (`__init__.py`, `som.py`, `live_overlay.py`)
- `tests/llm_planner/test_fix1_llm_planner.py`
- `tests/vision/test_live_som_cursor.py`
- `api/` (`__init__.py`, `server.py`)
- `browser_engine/cdp_attach.py`
- `overlay/` (`package.json`, `package-lock.json`, `main.js`, `preload.js`, `index.html`, `renderer.js`)
- `tests/overlay/test_fix2_overlay_api_cdp.py`, `tests/overlay/test_fix2_electron_smoke.py`
- `docs/fix2.md`
- `forms/` (`__init__.py`, `models.py`, `discovery.py`, `mapper.py`, `filler.py`)
- `tests/forms/test_fix3_smart_forms.py`
- `docs/fix3.md`
- `tests/benchmark/` (`run_metrics_and_15_tasks.py`, `test_benchmark_and_metrics.py`)
- `docs/benchmark_results.json`
- `docs/context-memory-notes.md`
- `tests/context_memory/` (`repro_step1.py`, `test_step1_repro.py`, `test_unit_context_memory_cli.py`, `test_step5_scenarios.py`, `test_hitl_ec2_and_coding_live.py`, `live_groq_situations.py`)
- `docs/context_memory_results.json`, `docs/live_groq_situations_report.json`, `docs/bugfix_5run_metrics.json`
- `tests/context_memory/test_bug3_bug4_ordinals_scroll.py`, `tests/context_memory/test_bug5_and_5run_suite.py`
- `aetherphoenix/` (`__init__.py`, `context_manager.py`, `memory.py`, `scope_resolver.py`)
- `docs/STANDARDS_CHECKLIST.md`, `docs/PROGRESS.md`, `docs/metrics.md`
- `CHANGES.md`
