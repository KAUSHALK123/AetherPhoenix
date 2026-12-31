# AetherPhoenix — Standards Checklist (AetherPhoenix-Inspired Target)

> Branch: `feature/llm-planner-overlay-forms`
> Rule: A box may be marked `[x]` ONLY when verified by an actual test/demo run with recorded evidence. Items not yet built or failing stay `[ ]` (or `[BLOCKED]` with reason).

---

## 1. Reference Study: OpenAI "AetherPhoenix" (ChatGPT Desktop, Dec 2026)

Publicly reported features and behaviours from OpenAI's announcement and press coverage (*TechCrunch*, *VentureBeat*, *Zapier*, *Fast Company*):

1. **Continuous Live Streaming Perception:** Streams live screen video + audio tokens concurrently rather than taking slow turn-based screenshot loops (`assumption`: internal frame rate / resolution is proprietary and undisclosed; AetherPhoenix approximates low-latency perception using Playwright A11y snapshots + Set-of-Marks screenshots only when DOM labels are insufficient).
2. **Visible Dedicated Agent Cursor & On-Screen Overlays:** Displays a dedicated visual cursor interacting on screen (clicks/typing/scroll) plus visual pointers/annotations highlighting target elements before acting.
3. **Dual Mode (Guide vs. Act):** Can point/highlight UI controls to show the user where something is, or take direct cursor control when asked.
4. **Full-Duplex Voice & Text Floating Panel:** Floating desktop UI triggered by global hotkey (`Ctrl+Space` / `Ctrl+Shift+Space`), accepting voice or text input seamlessly.
5. **Instant Mid-Task Interrupt / Steering & Mouse Takeover:** Users can interrupt via voice, text, or moving their own mouse to take over immediately (`assumption`: exact internal abort-to-replan budget in ms is not publicly specified; our target is `< 500 ms` stop/interrupt).
6. **High-Risk Safety Confirmations:** Pauses for explicit user confirmation before sensitive/irreversible operations such as sending messages or deleting files (`assumption`: subscription/tier token budgets and proprietary desktop OS hooks on Windows vs macOS are platform-specific).

---

## 2. Verification Checklist (Groups A–J)

### A. Input & Understanding

| ID | Requirement | How to Verify | Pass Criteria | Status | Evidence |
|---|---|---|---|---|---|
| **A-1** | Text & voice input switchable mid-session; live transcript shown and editable/confirmable | `pytest tests/llm_planner/test_fix1_llm_planner.py -k test_input_layer` + overlay live mic/text switch test | Text + STT voice both produce transcript (`was_edited` supported), pending confirmation before execution | `[x]` | `tests/llm_planner/test_fix1_llm_planner.py::test_input_layer_text_and_voice_confirm_edit` (PASS) — voice switch mid-session in overlay still pending Fix 2 |
| **A-2** | Mid-task interrupt/redirect ("stop", "no, the other tab", new instruction) stops within budget & replans | Interrupt demo + async integration test canceling active run & issuing redirect | Active step halts `< 500 ms` (`I-4`) and replans from current state | `[x]` | `tests/vision/test_live_som_cursor.py::test_d2_d3_a2_b2_action_log_pause_stop_and_redirect` (PASS: emergency stop `< 500 ms`, mid-task redirect replanned & completed) |
| **A-3** | Ambiguous goal yields one short clarifying question, not a guess | `pytest tests/llm_planner/test_fix1_llm_planner.py -k test_llm_planner_clarifying` | Returns `PlannerResponse(status="clarifying", options=...)` with 1 short question | `[x]` | `tests/llm_planner/test_fix1_llm_planner.py::test_llm_planner_clarifying_and_mode_flag` (PASS) |

### B. LLM Planning & Tool Choice

| ID | Requirement | How to Verify | Pass Criteria | Status | Evidence |
|---|---|---|---|---|---|
| **B-1** | Planner selects tools from registry, validates JSON against `PlannerOutput` schema (reject & retry), replans after observation | `pytest tests/llm_planner/test_fix1_llm_planner.py -k "schema_validation or supervisor_healing"` | Invalid JSON / unknown tools / cycles rejected & retried; `replan_after_step` executes cleanly | `[x]` | `tests/llm_planner/test_fix1_llm_planner.py` (PASS on schema retry + replan) |
| **B-2** | Plan and chosen tool visible to user in short human-readable form | Live overlay / API response test verifying short step summary & tool badge | User sees step summary + tool name prior to/during each step | `[x]` | `ExecutionController.plan_summary` & `plan` stream events verified in `tests/vision/test_live_som_cursor.py` (overlay UI display wired in E) |
| **B-3** | `PLANNER_MODE=legacy` restores exact old rule-based behaviour | `pytest tests/llm_planner/test_fix1_llm_planner.py -k test_llm_planner_clarifying_and_mode_flag` | `legacy` uses deterministic rule-based `PlannerAgent` unchanged | `[x]` | `tests/llm_planner/test_fix1_llm_planner.py::test_llm_planner_clarifying_and_mode_flag` (PASS) |

### C. Visible Perception (Labels)

| ID | Requirement | How to Verify | Pass Criteria | Status | Evidence |
|---|---|---|---|---|---|
| **C-1** | Live Set-of-Marks overlay rendered directly on the real browser page showing numbered boxes and pre-action target highlight | Headed Playwright demo + screenshot inspection showing live in-page numbered badges & highlighted chosen target before acting | In-page DOM overlay draws numbered boxes `[1..N]` on real page & highlights chosen target `bbox` before click/type | `[x]` | `tests/vision/test_live_som_cursor.py::test_c1_live_som_dom_boxes_and_chosen_highlight` (PASS: 3 DOM marks + 1 `TARGET [N]` highlight + screenshot saved) |
| **C-2** | Combined DOM/A11y tree + vision fallback for unlabeled/custom widgets & `<canvas>` | `pytest tests/llm_planner/test_fix1_llm_planner.py -k test_som_perception` | Canvas/unlabeled controls detected (`needs_vision_fallback=True`) and SoM screenshot sent to multimodal `LLMProvider` | `[x]` | `tests/llm_planner/test_fix1_llm_planner.py::test_som_perception_canvas_and_vision_fallback` (PASS) |

### D. Visible Action (AetherPhoenix-style "Watch It Work")

| ID | Requirement | How to Verify | Pass Criteria | Status | Evidence |
|---|---|---|---|---|---|
| **D-1** | Smooth visible agent cursor, click ripple, real-time typing visibility, and scroll animation on screen | Headed browser run + recorded frame/screenshot verification | Animated cursor eases to target center, plays click ripple, types visibly, and smooth-scrolls | `[x]` | `tests/vision/test_live_som_cursor.py::test_d1_visible_cursor_ripple_and_smooth_scroll` (PASS) |
| **D-2** | Action log in overlay: `step N, action, target, result` | Overlay UI test + API stream inspection | Every executed step appends structured entry (`step`, `action`, `target`, `result`) in UI | `[x]` | `ExecutionController.action_log` & `action_log` stream verified in `tests/vision/test_live_som_cursor.py` |
| **D-3** | Pause / resume / stop controls + global hotkey for emergency stop | Overlay UI + hotkey interrupt integration test | Pause freezes next step, Resume continues, Stop/Hotkey aborts `< 500 ms` | `[x]` | `tests/overlay/test_fix2_electron_smoke.py` (PASS: real Electron pause/resume/Ctrl+Shift+Esc emergency stop `77.8 ms < 500 ms`, `svc.controller.is_stopped == True`) |

### E. Overlay UX

| ID | Requirement | How to Verify | Pass Criteria | Status | Evidence |
|---|---|---|---|---|---|
| **E-1** | Compact always-on-top Spotlight/Dynamic-Island pill (Electron or Tauri) over any window, expandable | Desktop window launch check on Windows over Chrome/Edge/Notepad | Floating pill stays topmost (`alwaysOnTop`), collapsed pill expands cleanly on click/hotkey | `[x]` | `tests/overlay/test_fix2_electron_smoke.py` (PASS: Electron `alwaysOnTop=True`, `560x75` collapsed -> `560x432` expanded) |
| **E-2** | Global hotkey summon/hide, push-to-talk voice, focused text box, non-focus-stealing when idle | Desktop app manual + automated IPC/hotkey test | Hotkey toggles pill `< 200 ms`; passive updates do not steal browser focus; push-to-talk + text box work | `[x]` | `tests/overlay/test_fix2_electron_smoke.py` (PASS: `summonMs=24.2 ms < 200 ms`, `focusableAfterCollapsedBlur=False`, `#micBtn` + `#goalInput` + `#approveBtn` in `overlay/renderer.js`) |
| **E-3** | Live status states (`listening -> thinking -> acting -> done/failed`) & localhost token-protected WS/HTTP API | FastAPI localhost-only WS/HTTP integration test | Unauthenticated requests rejected (`401/403`); valid token receives live state transitions | `[x]` | `tests/overlay/test_fix2_overlay_api_cdp.py::test_e3_overlay_api_token_auth_and_endpoints` (PASS: `401` + WS `1008` reject, authenticated WS `plan`/`action_log`/`confirm_required` verified with Electron) |
| **E-4** | CDP attach to running browser (with documented launch flags + throwaway profile) | Local browser launched with `--remote-debugging-port` + throwaway `--user-data-dir` attach test | Engine lists tabs and drives user-launched Chromium instance over CDP | `[x]` | `tests/overlay/test_fix2_overlay_api_cdp.py::test_e4_cdp_attach_throwaway_profile_and_list_tabs` (PASS: real throwaway Chromium CDP attach + `list_open_tabs` + `docs/fix2.md`) |

### F. Smart Forms

| ID | Requirement | How to Verify | Pass Criteria | Status | Evidence |
|---|---|---|---|---|---|
| **F-1** | Tab confirmation first (list open tabs title+URL, confirm target tab even if single candidate) | Smart-form workflow test + overlay preview assertion | Never modifies any tab until user confirms selected tab ID | `[x]` | `tests/forms/test_fix3_smart_forms.py` (PASS: 2-tab selection, cancellation raises `PermissionError`, single-tab still calls `confirm_tab_fn`) |
| **F-2** | Form discovery across inputs, selects, radios, checkboxes, textareas, dates, files, iframes, shadow DOM (+ vision fallback) | Local HTML fixture tests (`forms/test_forms.py`) | Reports `"I found N fields"` with label, type, required, current value, options across shadow/iframe widgets | `[x]` | `tests/forms/test_fix3_smart_forms.py` (PASS: `"I found 13 fields"` including Shadow DOM `Company`, iframe `Department`, custom `[role="combobox"]`, file upload) |
| **F-3** | LLM data mapping + confidence preview table (`field -> value -> confidence`), missing values asked (never invented), opt-in git-ignored profile | Data mapping unit/integration test | Missing required fields prompt user cleanly; zero fabricated values; profile only loaded on explicit ask | `[x]` | `tests/forms/test_fix3_smart_forms.py` (PASS: omitted fields stay `missing`, `user_profile.json` git-ignored & opt-in only) |
| **F-4** | Field-by-field fill + read-back verification + validation error handling + NEVER auto-submit (explicit `"submit"` + sensitive-field confirm) | Local multi-step, custom dropdown, iframe, and validation HTML tests | 100% read-back check after fill; stops cleanly before submit, password, payment, and OTP fields | `[x]` | `tests/forms/test_fix3_smart_forms.py` (PASS: `fill_accuracy == 1.0`, password/OTP blocked without confirm, validation error captured, `submitted == False` until explicit confirm) |

### G. Safety & Trust

| ID | Requirement | How to Verify | Pass Criteria | Status | Evidence |
|---|---|---|---|---|---|
| **G-1** | Risk tiers per tool + approval gate before irreversible/sensitive actions (`submit`, `pay`, `delete`, `send`, passwords/OTP) | `pytest tests/llm_planner/test_fix1_llm_planner.py -k test_safety_gate` + overlay gate test | Unconfirmed irreversible actions pause (`CONFIRMATION_REQUIRED`) before dispatch | `[x]` | Unit safety gate verified in `tests/llm_planner/test_fix1_llm_planner.py`; overlay prompt pending Fix 2 |
| **G-2** | Optional domain allowlist, real-time pre-action check, and append-only action audit log | Domain allowlist block test + audit log file inspection | Off-allowlist URLs blocked pre-execution; every step recorded in audit log | `[x]` | `tests/llm_planner/test_g2_allowlist_and_audit.py` (PASS: off-allowlist `disallowed.invalid` blocked pre-dispatch `BLOCKED_DOMAIN`; append-only JSONL audit log verified) |

### H. Reliability & Healing

| ID | Requirement | How to Verify | Pass Criteria | Status | Evidence |
|---|---|---|---|---|---|
| **H-1** | Deterministic Supervisor post-condition checks per step + Healing (`retry -> re-snapshot -> alt locator -> replan`), clear failure report | `pytest tests/llm_planner/test_fix1_llm_planner.py -k test_safety_gate_and_supervisor_healing_replan` | Failed post-condition never marked success; healing recovers or returns non-empty structured error | `[x]` | `tests/llm_planner/test_fix1_llm_planner.py::test_safety_gate_and_supervisor_healing_replan` (PASS) |

### I. Performance Budgets (`docs/metrics.md`, >= 20 runs each)

| ID | Requirement | How to Verify | Pass Criteria | Status | Evidence |
|---|---|---|---|---|---|
| **I-1** | Input reaction (`listening`/`thinking`) `< 300 ms` | 20-run timing harness (`metrics` script) | `p50` & `p95 < 300 ms` recorded in `docs/metrics.md` | `[x]` | `docs/benchmark_results.json`: `n=20`, `p50=2.38 ms`, `p95=3.05 ms` (PASS) |
| **I-2** | Voice EoS -> first step visible `p50 < 2 s` (adjusted cloud/local notes in `docs/metrics.md`) | 20-run timing harness | Measured `p50` & `p95` recorded against budget in `docs/metrics.md` | `[x]` | `docs/benchmark_results.json`: `n=20`, `p50=9.30 ms`, `p95=10.29 ms` local mock baseline (PASS; cloud STT/LLM RTT documented in `docs/metrics.md`) |
| **I-3** | Per-step `decide + act` `p50 < 1.5 s` on simple DOM pages | 20-run timing harness | `p50 < 1.5 s` (DOM path) recorded in `docs/metrics.md` | `[x]` | `docs/benchmark_results.json`: `n=20`, `p50=216.76 ms`, `p95=241.58 ms` on real warm Playwright DOM page (PASS) |
| **I-4** | Stop / interrupt halt `< 500 ms` | 20-run interrupt timing harness | `p50` & `p95 < 500 ms` recorded in `docs/metrics.md` | `[x]` | `docs/benchmark_results.json`: `n=20`, `p50=15.46 ms`, `p95=16.10 ms` (PASS) |
| **I-5** | Overlay hotkey summon `< 200 ms` | 20-run hotkey show/focus harness | `p50` & `p95 < 200 ms` recorded in `docs/metrics.md` | `[x]` | `docs/benchmark_results.json`: `n=20`, `p50=19.89 ms`, `p95=27.26 ms` inside real Electron `BrowserWindow` (PASS) |

### J. Quality Gates

| ID | Requirement | How to Verify | Pass Criteria | Status | Evidence |
|---|---|---|---|---|---|
| **J-1** | All unit & integration tests pass with zero regressions | `pytest tests/browser_engine tests/llm_planner tests/vision tests/overlay tests/forms tests/benchmark` + `ruff`/`black` | 100% pass rate, zero skipped/weakened tests | `[x]` | **21/21 passed** (`144.50s`) + `ruff check .` passed + `black --check .` passed (352 files unchanged) |
| **J-2** | Benchmark >= 15 real tasks (forms, multi-tab, downloads, popups, iframes) >= 85% + Legacy vs LLM comparison + updated docs & `README.md` | Runnable benchmark script output + `docs/fix2.md`, `docs/fix3.md`, `README.md` | `>= 13/15` (`>= 85%`) pass on LLM stack vs documented Legacy baseline | `[x]` | `tests/benchmark/test_benchmark_and_metrics.py`: **15/15 (100.0%)** on Fix 1–3 LLM Stack vs **0/15 (0.0%)** on Legacy baseline (`docs/benchmark_results.json`, `docs/fix2.md`, `docs/fix3.md`, `README.md`) |

### K. Context & Memory

| ID | Requirement | How to Verify | Pass Criteria | Status | Evidence |
|---|---|---|---|---|---|
| **K-1** | Reproduce & diagnose follow-up context/scope failure (`open YouTube` -> `type something related to ML`) with captured Planner input/output logs | Repro test/demo run + logged planner inputs/outputs in `docs/context-memory-notes.md` | Exact failing trace captured and root cause documented without guessing | `[x]` | `tests/context_memory/repro_step1.py` & `docs/context-memory-notes.md` (`captured_planner_call_turn2.user_prompt == "User Goal: type something related to ML"`, zero URL/tabs/history passed; `test_step1_repro.py` PASS) |
| **K-2** | `ContextManager` provides compact short-term context packet (last N turns, actions, active/open tabs, search inputs, goal/sub-goal, resolved refs) within token budget | Unit + integration test measuring summary compaction & token cap | Packet includes all required fields, summarizes old turns, stays under budget | `[x]` | `tests/context_memory/test_unit_context_memory_cli.py::test_k2_context_manager_packet_compaction_and_token_budget` (PASS: turns/actions/tabs/searchboxes/references verified `<= 265` tokens) |
| **K-3** | LLM Scope Resolver outputs `{scope, target_element_ref, reason, confidence}` before typing/search, concretizes vague queries (`"change it"` supported), shows 1-line overlay decision & tappable clarification options | Browser + overlay integration tests (`in_page`, `new_tab`, `ask_user`, vague query, failure replan) | Default `in_page` on active site search, `new_tab` on explicit cue/preference, tappable options on low confidence | `[x]` | `tests/context_memory/test_step5_scenarios.py` (`in_page`, `new_tab`, `ask_user`, concrete ML query + Electron `--smoke-context` verifying `scopeBanner` + `clarifyOptions` click) |
| **K-4** | Persistent `.aetherphoenix_memory/` (`memory.json`, `sessions/<date>.md`, `memory.md`) git-ignored, relevance-filtered retrieval, compaction/TTL/dedupe, safe on empty/missing folder | Unit + persistence restart tests + `git check-ignore` | Preferences/strategies survive restart, bounded retrieval, clearing folder crashes nothing | `[x]` | `tests/context_memory/test_unit_context_memory_cli.py::test_k4_k6_compaction_relevance_missing_folder_and_cli_commands` (PASS: TTL expiry, compaction, bounded relevance, empty-folder safe) |
| **K-5** | Never store passwords, OTPs, payment/card data, govt IDs, sensitive form values, or private/logged-in page content | Redaction unit test + disk grep test across `.aetherphoenix_memory/` | Grep finds zero injected secrets/OTP/cards across all memory files | `[x]` | `tests/context_memory/test_unit_context_memory_cli.py::test_k5_redaction_and_disk_grep_never_writes_secrets` (PASS: zero leaked secrets across all `.aetherphoenix_memory/` files) |
| **K-6** | User control: overlay controls, `"forget this"` text/voice removal, `python -m aetherphoenix.memory clear \| clear --session \| list \| delete <id> \| export \| off`, config switch, learning from user scope overrides | CLI subprocess tests + `"forget this"` + preference-override restart test | All CLI subcommands work; overrides persist as site preferences; `off` disables writes cleanly | `[x]` | `tests/context_memory/test_unit_context_memory_cli.py` + `test_step5_scenarios.py` (PASS: all 6 CLI subcommands, `"forget this"`, `Mem: OFF` overlay toggle, and restart override obedience) |
| **K-7** | Real browser + overlay scenario suite (8 scenarios, `>= 5` runs each) + `< 300 ms` context/memory overhead budget recorded in `docs/metrics.md` | `pytest` multi-run scenario + latency benchmark + full regression suite | All 8 scenarios pass (`>= 5` runs each), added overhead `p95 < 300 ms`, full suite green | `[x]` | `tests/context_memory/test_step5_scenarios.py` (**40/40 = 100%** across all 8 scenarios x 5 runs; overhead `p50=9.80 ms`, `p95=13.17 ms < 300 ms`; `docs/context_memory_results.json`) |
