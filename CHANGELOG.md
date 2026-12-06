# Changelog

All notable changes to AetherPhoenix on branch `feat/live-browser-automation` are documented in this file.

## [Phase 6] - 2026-12-06 — Scripted Demos & Measured Documentation
### Added
- **5 Scripted Fixture Demos (`backend/tests/tools/test_phase6_demos.py`, `backend/tests/fixtures/site/captcha.html`):** Verified autofilled registration with approved profile memory, multi-step wizard, overlay dismissal, CAPTCHA user takeover, and order-timeout verify-before-retry.
- **README Measured Status (`README.md`):** Added Live Browser Automation setup, feature flags, and "What Works and What Does Not" table grounded in measured test results.

## [Phase 5] - 2026-12-06 — Safety for State-Changing Actions
### Added
- **Feature Flag (`backend/app/core/config.py`):** Added `VERIFY_BEFORE_RETRY_ENABLED` (default `False`).
- **State-Changing Safety (`backend/app/tools/browser/state_safety.py`, `backend/tests/tools/test_phase5_order_safety.py`):** Added `execute_state_changing_with_verify()`, `validate_domain_allowlist()`, `should_pause_for_sensitive_field()`, and 25-run `"place order"` timeout comparison (`phoenix_with_guard`: 25/25 completions, 0 duplicates, 0 lost orders vs. `naive_retry`/`phoenix_without_guard`: 75 duplicates).

## [Phase 4] - 2026-12-06 — Local 4-Type Memory (With Consent)
### Added
- **Feature Flag (`backend/app/core/config.py`):** Added `MEMORY_ASSISTED_HEALING_ENABLED` (default `False`).
- **Memory Store & Sensitive Blocklist (`backend/app/memory/sensitive_guard.py`, `backend/app/memory/agent_memory.py`):** Implemented working, episodic, user-approved profile, and procedural memory in SQLite + vector cosine scoring (`relevance + recency + importance`), plus sensitive-field blocklist (passwords, OTP, CVV, card, Aadhaar, PAN, bank accounts).
- **Memory API & Dashboard Panel (`backend/app/api/endpoints/memory.py`, `frontend/src/pages/MemoryPage.tsx`):** Added `/api/v1/memory` CRUD/search/forget endpoints and `/memory` UI panel.

## [Phase 3] - 2026-12-06 — Visible Agent & Live Dashboard View
### Added
- **Feature Flag (`backend/app/core/config.py`):** Added `LIVE_AGENT_VIEW_ENABLED` (default `False`).
- **Live Agent Session & Replay Logs (`backend/app/tools/browser/live_session.py`, `backend/app/api/endpoints/live_agent.py`):** Added Pause, Step once, Resume, Stop, Speed slider, Headed toggle, Takeover/Hand-back mode, plain-language step narration with sensitive-value masking, WebSocket frame broadcasting, and replayable JSON run logs (`artifacts/live_runs/`).
- **UI-Aware Approval Wait (`backend/app/core/permissions/manager.py`):** Added `abort_if_no_ui` + `ui_connected_checker` so missing/closed UI clients abort safely instead of hanging 30 s.
- **Dashboard Live Agent View (`frontend/src/pages/LiveAgentPage.tsx`, `frontend/src/routes.tsx`):** Added `/live-agent` with dashboard-layer virtual cursor and highlight box (no page injection), step timeline, playback/takeover controls, and screenshot-backed approval card.

## [Phase 2] - 2026-12-06 — Vision & Mouse/Screen Control (Flag OFF by Default)
### Added
- **Feature Flag (`backend/app/core/config.py`):** Added `VISION_CONTROL_ENABLED` (default `False`).
- **Computer-Use Fallback (`backend/app/tools/browser/vision_control.py`):** Added `VisionFallbackExecutor` (DOM-first always; vision fallback only when DOM fails, using Playwright `page.mouse` and `page.keyboard` inside viewport), `map_screenshot_to_viewport()` / `map_viewport_to_screenshot()` DPI scaling, `detect_sensitive_boxes()` + `redact_screenshot()` (blacks out password, OTP, card, and ID fields before screenshots leave the machine), `DesktopWindowGuard` (OS-level mouse/keyboard requires explicit permission and window bounds), step budget, timeout, `dry_run` mode, and `stop()` control.
- **Adapter Integration & Acceptance Suite (`backend/app/tools/browser/interface.py`, `backend/tests/tools/test_phase2_vision_acceptance.py`):** Added unit tests and 20-run broken-DOM-locator acceptance tests on the local fixture site.

## [Phase 1] - 2026-12-06 — Reliable DOM-First Browser Automation
### Added
- **Typed Browser Action Schema (`shared/contracts/browser_actions.py`):** Added `BrowserActionType` (`open_url`, `click`, `type`, `select`, `check`, `upload_file`, `press_key`, `wait_for`, `extract_text`, `switch_tab`, `handle_frame`, `screenshot`), `LocatorSpec`, `PostconditionSpec`, `BrowserObservation`, `BrowserActionOutcome`, and `get_action_risk_level()` (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`).
- **Accessibility-First Locator & Postcondition Engine (`backend/app/tools/browser/dom.py`):** Added `DOMAutomation.resolve_locator()` (role $\rightarrow$ label $\rightarrow$ placeholder $\rightarrow$ text $\rightarrow$ CSS/XPath fallback), `observe()` (`aria_snapshot` + screenshot), `verify_postcondition()`, and `execute_typed_action()`.
- **Feature-Flagged Adapter Routing (`backend/app/core/config.py`, `backend/app/tools/browser/interface.py`):** Added `DOM_BROWSER_ENABLED` (default `False`) and Permission Manager risk-level enforcement for typed browser actions.
- **Local Fixture Site & Acceptance Suite (`backend/tests/fixtures/site/`, `backend/tests/tools/test_phase1_dom_acceptance.py`):** Added local test pages for login, signup with validation, dropdowns/checkboxes/radios, multi-step wizard, file upload, cookie banner + modal overlay, iframe, delayed content, and slow endpoint.

### Fixed
- **Path-With-Spaces Truncation (`backend/app/planner/decomposer.py`):** Fixed `_decompose_directory_inspection_goal()` to preserve quoted and unquoted Windows paths containing spaces, with unit tests in `backend/tests/planner/test_decomposer_paths.py`.
