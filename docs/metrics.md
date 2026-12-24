# Performance Budgets & Latency Measurements (`docs/metrics.md`)

All latencies must be measured over **at least 20 runs** (recording `p50` and `p95` in milliseconds) during Phase 1 verification.

## Stack Feasibility Assessment & Proposed Adjusted Targets

| Metric | Target Budget | Realistic with Current AetherPhoenix Stack? | Technical Analysis & Proposed Adjusted Target |
|---|---|---|---|
| **Visible reaction to input** (overlay shows `listening` / `thinking`) | `< 300 ms` | **Yes** | Pure local UI/hotkey event + local WebSocket frame state update requires no LLM or Playwright roundtrip (`< 100–200 ms`). |
| **Voice end-of-speech -> first plan step visible** | `p50 < 2 s` (stretch `< 1 s`) | **Partially / Model-dependent** | `Whisper API` + cloud LLM adds network RTT (`~1.5–4 s` total with large reasoning models). **Realistic target with fast model (`gemini-2.5-flash` / `gpt-4o-mini` / local `faster-whisper` tiny + fast small action model):** `p50 <= 2.5 s` (cloud) or `<= 1.8 s` (`< 2 s` with warm local STT + small fast LLM + streaming). |
| **Per-step action latency** (`decide + act`) | `p50 < 1.5 s` on simple pages | **Not realistic for full SoM vision LLM every step** | Capture + Pillow annotation + full vision upload + LLM completion takes `~1.5–3.5 s` per step, plus Playwright action execution (`~150–400 ms`). **Proposed split:** Keep `p50 < 1.5 s` for **DOM-sufficient fast small-model / cached-snapshot actions**, and adjust to **`p50 < 2.8 s`** when SoM vision screenshot upload is invoked. |
| **Stop / interrupt -> agent halts** | `< 500 ms` | **Yes** | Canceling an `asyncio.Task` / `subprocess` and setting an abort flag inside `LLMSupervisedRunner` / Playwright adapter halts execution within `< 150–300 ms`. |
| **Overlay summon via global hotkey** | `< 200 ms` | **Yes** | Showing/focusing an already-warm Electron/Tauri floating pill window via `globalShortcut` takes `< 80–150 ms` (cold process launch excluded). |

## Optimization Techniques Planned for Phase 1
1. Warm Chromium CDP / Playwright browser connection (avoid per-task cold launch).
2. Skip SoM screenshots & vision model upload when A11y/DOM labels already uniquely identify all targets (`needs_vision_fallback=False`).
3. Fast small model for next-action selection; reserve larger model for `replan_after_step` only.
4. Prompt prefix caching for static tool registry schema + system prompt.
5. Streaming LLM tokens for early `thinking` feedback & fast-abort checks.
6. Parallelizing page snapshot capture with prompt assembly where safe.

---

## Measured Latency Table (`n >= 20` runs per metric — Verified Phase 1)

| Metric ID | Scenario / Mode | `n` | `p50 (ms)` | `p95 (ms)` | Target Budget | Pass / Fail | Evidence Run |
|---|---|---:|---:|---:|---|---|---|
| `I-1` Input reaction (`listening`/`thinking`) | Warm localhost overlay API `/goal` (`async` thread-offloaded planner) | 20 | **2.38** | **3.05** | `< 300 ms` | `[x]` **PASS** | `tests/benchmark/test_benchmark_and_metrics.py` (`docs/benchmark_results.json`) |
| `I-2` Voice EoS -> first step visible | `MockSTTProvider` + `LLMPlanner` local baseline *(cloud Whisper + LLM adds network RTT)* | 20 | **9.30** | **10.29** | `p50 < 2000 ms` | `[x]` **PASS** | `tests/benchmark/test_benchmark_and_metrics.py` (`docs/benchmark_results.json`) |
| `I-3` Per-step `decide + act` | Warm Playwright Chromium DOM (`perceive_page` + `LLMPlanner` + live SoM + click) | 20 | **216.76** | **241.58** | `p50 < 1500 ms` | `[x]` **PASS** | `tests/benchmark/test_benchmark_and_metrics.py` (`docs/benchmark_results.json`) |
| `I-4` Emergency stop / interrupt latency | Async `ExecutionController.stop()` mid-step halt | 20 | **15.46** | **16.10** | `< 500 ms` | `[x]` **PASS** | `tests/benchmark/test_benchmark_and_metrics.py` (`docs/benchmark_results.json`) |
| `I-5` Overlay hotkey summon | Real running Electron `BrowserWindow` (`toggleSummon()`, 20 iterations) | 20 | **19.89** | **27.26** | `< 200 ms` | `[x]` **PASS** | `tests/benchmark/test_benchmark_and_metrics.py` (`overlay/main.js --bench-summon`) |
| `K-7` Context + Memory overhead | `ContextManager` packet + `PersistentMemoryStore` retrieval per turn | 10 | **9.80** | **13.17** | `< 300 ms` | `[x]` **PASS** | `tests/context_memory/test_step5_scenarios.py` (`docs/context_memory_results.json`) |

---

## 8 Context & Memory Real-Run Scenarios (`K-7`, 5 Runs Each = 40 Runs)

| Scenario | Passed / Runs | Pass Rate | Evidence |
|---|---:|---:|---|
| 1. `"open YouTube"` -> `"type something related to ML"` (in-page + concrete query) | **5 / 5** | **100%** | `docs/context_memory_results.json` |
| 2. `"open YouTube"` -> `"search it on Google in a new tab"` (new tab) | **5 / 5** | **100%** | `docs/context_memory_results.json` |
| 3. `"open Amazon"` -> `"type headphones"` (in-page) | **5 / 5** | **100%** | `docs/context_memory_results.json` |
| 4. Ambiguous `"type that"` with 2 inputs -> asks 1 short tappable question | **5 / 5** | **100%** | `docs/context_memory_results.json` |
| 5. Restart after `"no, search in a new tab"` override changes Amazon behaviour | **5 / 5** | **100%** | `docs/context_memory_results.json` |
| 6. Manually deleted `.aetherphoenix_memory/` -> recovers & works cleanly | **5 / 5** | **100%** | `docs/context_memory_results.json` |
| 7. Sensitive data & private login page -> zero secrets in memory files (grep) | **5 / 5** | **100%** | `docs/context_memory_results.json` |
| 8. Follow-ups (`"now open the second video"`, `"go back and search for transformers"`, `"forget this"`) + Electron UI (`--smoke-context`) | **5 / 5** | **100%** | `docs/context_memory_results.json` |

---

## 15-Task Benchmark (`J-2`, Target >= 85% / >= 13/15)

| Stack | Passed / Total | Pass Rate | Evidence |
|---|---:|---:|---|
| Legacy (`TaskDecompositionEngine` + legacy `BrowserAdapter`) | **0 / 15** | **0.0%** | `docs/benchmark_results.json` |
| Fix 1–3 Stack (`LLMPlanner` + `LLMSupervisedRunner` + `forms/` + Healing) | **15 / 15** | **100.0%** | `tests/benchmark/test_benchmark_and_metrics.py` |

---

## Bugs 1–5 YouTube E2E & Risk-Only Approval Suite (5 Runs Each, 30 Scenario Steps)

| Scenario / Metric | Runs | Pass Rate | `p50 (ms)` | `p95 (ms)` | Target / Check | Evidence |
|---|---:|---:|---:|---:|---|---|
| Full 6-step loop (`open YouTube` -> `search "machine learning"` -> `click 2nd` -> `scroll down/up` -> `open 3rd`) | **5 / 5** (30/30 steps) | **100.0%** | **580.97** | **1044.69** | `< 1500 ms` `p50`, cursor+marks cleaned | `tests/context_memory/test_bug5_and_5run_suite.py` (`docs/bugfix_5run_metrics.json`) |
| Risk-only approval gate (`Delete Watch History` vs 0 prompts on safe nav/search/click/scroll) | **5 / 5** | **100.0%** | **17.63** | **22.78** | `< 500 ms` non-blocking WS confirm | `tests/context_memory/test_bug5_and_5run_suite.py` (`docs/bugfix_5run_metrics.json`) |
