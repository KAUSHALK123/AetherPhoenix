# Open-Source Browser Automation Engine Comparison (Phase 2)

**Evaluated:** 2026-12-18 (live GitHub API verification)  
**Branch:** `feature/browser-automation-engine`  
**License Constraint (Hard Rule 5):** Permissive licenses only (`MIT` / `Apache-2.0` / `BSD`). `GPL`/`AGPL`/unlicensed repositories are excluded.

---

## 1. Candidate Comparison Matrix

| Candidate | Stars | Last Push (`pushed_at`) | License | Open Issues | Headless & Headed | Works Without LLM? | Tabs / Downloads / Uploads / Iframes / Popups / Login | Python Embedding Ease | Eligibility |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- | :---: | :--- |
| **Playwright (`playwright-python`) + A11y-Tree Snapshot (`playwright-mcp` pattern)** | 15,188 (`playwright-python`) / 102,826 (`playwright`) / 41,208 (`playwright-mcp`) | 2026-12-18 / 2026-12-17 | **Apache-2.0** | 3 / 26 / 4 | **Yes (Both)** | **Yes (100% deterministic ARIA/locator engine)** | **All 6 native** (`pages`, `expect_download`, `set_input_files`, `frame_locator`, `dialog`/`page`, `storage_state`) | **5/5** (already in Python env) | **RECOMMENDED** |
| **browser-use (`browser-use/browser-use`)** | 123,833 | 2026-12-16 | **MIT** | 596 | **Yes (Both)** | **No** (core agent loop requires LLM) | All 6 via CDP/Playwright | **4/5** (Python, heavy LLM deps) | Reference for optional `LLMFallbackPlanner` |
| **Stagehand (`browserbase/stagehand`)** | 26,366 | 2026-12-18 | **MIT** | 528 | **Yes (Both)** | **No** (`act`/`extract` require LLM) | All 6 via Playwright | **2/5** (TypeScript-first) | Reference for single-step fallback schema |
| **Skyvern (`Skyvern-AI/skyvern`)** | 23,716 | 2026-12-18 | **AGPL-3.0** | 330 | Yes | No (Vision+LLM) | Yes | N/A | **DISQUALIFIED (AGPL-3.0)** |
| **Nanobrowser (`nanobrowser/nanobrowser`)** | 14,599 | 2026-12-04 | **Apache-2.0** | 130 | **No** (Chrome extension, headed only) | **No** (requires LLM) | Partial (extension APIs) | **1/5** (TypeScript extension) | Not suitable |
| **LaVague (`lavague-ai/LaVague`)** | 6,403 | 2025-01-21 | **Apache-2.0** | 108 | Yes | **No** (requires LLM action engine) | Limited | **2/5** (stale since Jan 2025) | Not suitable (stale) |
| **Agent-E (`EmergenceAI/Agent-E`)** | 1,259 | 2026-12-12 | **MIT** | 25 | Yes | **No** (AutoGen LLM agents) | Partial (Playwright DOM distillation) | **3/5** (AutoGen coupling) | Not suitable |
| **Patchright (`patchright-python`)** | 1,626 | 2026-12-17 | **Apache-2.0** | 3 | Yes (Both) | Yes (Playwright API fork) | All 6 | **4/5** | Optional stealth swap-in only |

---

## 2. Recommendation

**Recommended Engine:** **Playwright (`playwright-python`, Apache-2.0) with Accessibility-Tree Snapshots + Stable Element Refs** (following the `playwright-mcp` Apache-2.0 snapshot-and-ref architecture), paired with an optional, **off-by-default** `LLMFallbackPlanner` (supporting Ollama and API providers, inspired by `browser-use`/`Stagehand` single-action schema).

### Why This Wins for AetherPhoenix
1. **100% Deterministic & LLM-Free by Default:** Playwright's native ARIA snapshots (`aria_snapshot`) + deterministic role/name/text/CSS locator resolution execute reliably without any LLM or API key.
2. **Full Browser Surface Support:** Native handling for multi-tab (`context.pages` / popup pages), file downloads (`expect_download`), file uploads (`set_input_files`), iframes (`frame_locator`), JS dialogs (`alert`/`confirm`/`prompt`), and login/cookie persistence (`storage_state` / persistent context) in both **headless and headed** modes.
3. **Permissive License & Zero Friction:** `Apache-2.0`, already installed in the AetherPhoenix backend environment, with zero `AGPL`/`GPL` contamination.
4. **Fits Planner $\to$ Worker $\to$ Supervisor $\to$ Healing:** Keeps AetherPhoenix's DAG orchestrator in full control while giving Worker a clean `browser_engine.BrowserAdapter`, Supervisor explicit post-condition checks, and Healing deterministic multi-strategy browser recovery.

---

**Next Step (Awaiting Approval):** Approve this recommendation to proceed to **Phase 3** (implementing `browser_engine/`, wiring behind a config flag, Supervisor post-conditions, deterministic browser Healing, and optional off-by-default `LLMFallbackPlanner`).
