# AetherPhoenix — Phase 0 Progress Log

> Started on branch `feature/llm-planner-overlay-forms`. This log is updated after each verified checklist item so any session can resume cleanly.

## Current Phase
- **Phase 0 (Checklist & Baselines Only):** Complete. Awaiting `"approved"` before Phase 1 build loop.

## Session Log
*(Entries appended per completed checklist item in Phase 1)*

| Date | Item ID | Summary of Change | Verification / Evidence | Key Numbers / Lessons |
|---|---|---|---|---|
| 2026-12-24 | `C-1`, `D-1`, `D-2`, `A-2`, `B-2` | Added `vision/live_overlay.py` (in-page numbered SoM boxes, `TARGET [N]` pre-action highlight, smooth SVG cursor, click ripple, smooth scroll), `llm_planner/execution_controller.py` (pause/resume/stop/redirect + structured `action_log`), fixed `build_candidate_locators` tuple unpacking in `vision/som.py`, fixed stale `_last_snapshot` refresh in `browser_engine/adapter.py`. | `pytest tests/vision/test_live_som_cursor.py tests/llm_planner/test_fix1_llm_planner.py tests/browser_engine/test_browser_engine_suite.py -v` -> **14 passed in 53.14s** | Unpacking `(strat, loc)` from `build_candidate_locators` restored real `eN` ARIA refs; auto-refreshing `adapter._last_snapshot` on URL change fixed Task 5 multi-tab download flakiness. |
| 2026-12-24 | `D-3`, `E-1`, `E-2`, `E-3`, `E-4` | Added localhost token-protected FastAPI+WS server (`api/server.py`), Electron always-on-top Dynamic-Island pill (`overlay/`), CDP attach & throwaway profile helper (`browser_engine/cdp_attach.py`), and `docs/fix2.md`. | `pytest tests/overlay -v` -> **3 passed in 7.48s** (real Electron + real Chromium CDP attach) | Unsetting `ELECTRON_RUN_AS_NODE` is required inside Electron-based IDE shells; real Electron `summonMs=24.2 ms` (`<200 ms`), `stopMs=77.8 ms` (`<500 ms`), `alwaysOnTop=True`, non-focus-stealing on collapsed blur verified. |
| 2026-12-24 | `F-1`, `F-2`, `F-3`, `F-4` | Added `forms/` (`models.py`, `discovery.py`, `mapper.py`, `filler.py`), `/forms/run` overlay route in `api/server.py`, `form_info` preview card in `overlay/renderer.js`, git-ignored `forms/user_profile.json`, and `docs/fix3.md`. | `pytest tests/forms/test_fix3_smart_forms.py -v` -> **2 passed in 4.94s** | `data-aether-fid` attribute tagging inside `frame.evaluate` + deep shadowRoot traversal gives 100% read-back fill accuracy across nested iframes, open shadow DOM, custom ARIA comboboxes, file inputs, and multi-step forms while blocking password/OTP & auto-submit cleanly. |
| 2026-12-24 | `G-2` | Added `llm_planner/audit.py` (`ActionAuditLogger`, `is_url_in_allowlist`), `check_pre_action_policy` in `llm_planner/safety.py`, and pre-action URL/domain enforcement + append-only JSONL audit logging in `LLMSupervisedRunner`. | `pytest tests/llm_planner/test_g2_allowlist_and_audit.py -v` -> **1 passed in 2.93s** (and full 20-test regression suite passed 19/19 prior cases) | Pre-action URL checks block disallowed navigation targets AND disallowed active URLs before tool execution, recording `pre_action_blocked` + `action_executed` immutably. |
