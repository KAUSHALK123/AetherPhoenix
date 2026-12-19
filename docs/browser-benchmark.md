# Browser Automation Benchmark (Phase 4)

**Branch:** `feature/browser-automation-engine`  
**Engine:** `browser_engine/` (`playwright-python` + ARIA accessibility-tree snapshots with `[eN]` refs)  
**Test Environment:** Windows 11, Python 3.13.3, headless Chromium via Playwright (`chrome` channel fallback), local HTTP test server (`tests/browser_engine/test_browser_engine_suite.py`).

---

## 1. 12-Task Benchmark Results

| # | Browser Task | Legacy (`DOM_BROWSER_ENABLED=False`) | `browser_engine` ON (LLM OFF) | `browser_engine` ON (LLM ON) |
| :-: | :--- | :---: | :---: | :---: |
| 1 | Search & open result | FAIL (`DOM_BROWSER_ENABLED=False`) | **PASS** | **PASS** |
| 2 | Form fill & submit | FAIL (`DOM_BROWSER_ENABLED=False`) | **PASS** | **PASS** |
| 3 | Login-less scraping | FAIL (`Browser session not started`) | **PASS** | **PASS** |
| 4 | Multi-tab (`target="_blank"` + `switch_tab`) | FAIL (`DOM_BROWSER_ENABLED=False`) | **PASS** | **PASS** |
| 5 | File download (`expect_download` + byte check) | FAIL (`Unknown browser action: download`) | **PASS** | **PASS** |
| 6 | Pagination (`Next` $\to$ Page 2) | FAIL (`DOM_BROWSER_ENABLED=False`) | **PASS** | **PASS** |
| 7 | Dropdown selection (`<select>`) | FAIL (`DOM_BROWSER_ENABLED=False`) | **PASS** | **PASS** |
| 8 | Iframe interaction (`aria_snapshot` + click) | FAIL (`DOM_BROWSER_ENABLED=False`) | **PASS** | **PASS** |
| 9 | JS dialog handling (`confirm` accept) | FAIL (`Unknown browser action: handle_dialog`) | **PASS** | **PASS** |
| 10 | Cookie banner overlay auto-dismissal | FAIL (`DOM_BROWSER_ENABLED=False`) | **PASS** | **PASS** |
| 11 | File upload (`set_input_files`) | FAIL (`DOM_BROWSER_ENABLED=False`) | **PASS** | **PASS** |
| 12 | Session / cookie persistence (`storage_state`) | FAIL (`Executable doesn't exist`) | **PASS** | **PASS** |
| **Total** | **12 Real Browser Tasks** | **0 / 12 (0.0%)** (`0.60 s`) | **12 / 12 (100.0%)** (`6.99 s`) | **12 / 12 (100.0%)** (`6.68 s`) |

---

## 2. LLM Fallback Verification (`test_llm_fallback_recovers_missing_target`)
- When given an intentionally unresolvable CSS selector (`#wrong-btn`) on `/cookie`:
  - **Deterministic-only (`LLMFallbackConfig(enabled=False)`):** Fails cleanly with structured error (`success=False`).
  - **With `LLMFallbackConfig(enabled=True)` (mocked single-step planner):** Proposes `#target-btn`, executes click, and succeeds (`strategy_used="llm_fallback:click"`).

---

## 3. Pytest Verification
- Command: `python -m pytest tests/browser_engine/test_browser_engine_suite.py -v`
- Result: **3 passed** (`test_12_browser_tasks_pass_with_engine_v2`, `test_worker_bridge_end_to_end`, `test_llm_fallback_recovers_missing_target`).
