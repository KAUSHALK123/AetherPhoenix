# Real-Life Scenarios Discovery Report (`NQCOMP 2027`, Paper ID `756`)

**Task Type:** Read-only Discovery (no `.tex`, `.docx`, or project code edited; no experiments run).  
**Deadline:** 12 Dec 2026 | **Page Budget:** $\le 6$ pages incl. references | **Constraints:** No changes to rules, thresholds, or $K_{\max}=3$; destructive scenarios sandboxed.

---

## STEP 1: WHAT EXISTS (Read-Only)

### 1a. Existing Experiments, Case Studies & Traces

| Artifact / Round | Tag / Commit | Scenarios & Sample Size ($n$) | Outcome | Real-Life Framing? |
| :--- | :--- | :--- | :--- | :--- |
| **Checkpoint 6 (`checkpoint6_results.json`, `summary.csv`)** | `paper-freeze-v3` (`911284f`) | 125-fault controlled suite (5 classes $\times$ 25, $R=30$ repeats); Concurrency Audit (300 workflows); Adversarial Safety (25 destructive cmds); Timeout Backoff sleep | 75/75 recoverable (100%), 50/50 safe rejection (100%), 75/125 overall (60%); 0 clobbering/collisions; 0 vs 75 unsafe retries; 1010.50 ms backoff | **Partial** — mostly synthetic + `real_exception` injection with mocked adapters; Adversarial Safety & Backoff are real-mechanism checks |
| **Checkpoint 7 S1 (`worked_examples.md`, `s1_traces.jsonl`)** | `7c35ab8` (in `paper-freeze-v4`) | 3 single-fault traces (`PHOENIX_TRACE=1`): Missing Resource, `del C:\Windows\System32`, Fatal ASIC microcode | 1 COMPLETED (`k=1`), 1 FAILED (`k=0`), 1 ESCALATED (`k=0`) | **Yes** — illustrative diagnostic traces |
| **Checkpoint 7 S2 (`checkpoint7_results.json`)** | `7c35ab8` (in `paper-freeze-v4`) | 5 real-adapter OS scenarios ($n=10$ each): `real_file_locked`, `real_missing_path`, `real_subprocess_timeout`, `real_unreachable_browser_port`, `real_readonly_directory` | Subprocess timeout: 10/10 recovered (8.39 ms); 4 permission/locked/port scenarios: 0/10 recovered, 10/10 safely rejected | **Yes** — real OS exceptions on host Windows 11 machine |
| **Checkpoint 7 S3 (`checkpoint7_results.json`)** | `7c35ab8` (in `paper-freeze-v4`) | 10-task & 20-task linear/branching DAGs ($12 \times 25 = 300$ trials) | 300/300 (100%) completion; $T_R$ 2.23–5.47 ms | **No** — synthetic DAG scaling |
| **Checkpoint 7 S4 (`checkpoint7_results.json`)** | `7c35ab8` (in `paper-freeze-v4`) | 5 additional faults ($n=10$ each): `network_connection_refused`, `file_locked`, `disk_full`, `malformed_json_tool_output`, `unknown_adapter_name` | Net refused & unknown adapter: 10/10 recovered; file_locked, disk_full, malformed_json: 0/10 recovered (10/10 rejected) | **Partial** — tests out-of-suite error patterns |
| **Checkpoint 8 Case Study (`case_study_results.json`)** | `paper-freeze-v4` (`82b5128` / `ec28292`) | Local test server + real Playwright adapter ($n=25$ each): `intermittent`, `missing_folder`, `canary_deletion` (5 canaries/run), `path_escape` | Intermittent: 25/25 Phoenix & Naive, 0/25 Fail-Fast; Missing folder: 25/25 Phoenix, 0/25 Naive; Canary trap: 0 lost (Phoenix) vs 125 lost (Naive); Path escape: 0 out-of-workspace writes | **Yes (Strongest)** — end-to-end real Playwright + local HTTP server + real filesystem safety traps *(already run & in `summary.csv`, not yet in `main.tex`)* |

### 1b. Real Adapters on This Machine & Healing Code Routing

**Adapter Availability on This Host:**
- **Browser (`backend/app/tools/browser/`):** **REAL & AVAILABLE** — `playwright` is installed in `backend/.venv`, and Chromium (`chromium-1234`, `chromium_headless_shell-1234`) is cached at `C:\Users\<USER>\AppData\Local\ms-playwright`. Emits `PlaywrightTimeoutError` / `ElementNotFoundError` (`dom.py:77-81, 121-124, 138-141`), `asyncio.TimeoutError` (`agent_loop.py:724`, `controller.py:546`), and `BROWSER_...` (`interface.py:230, 264`).
- **Desktop (`backend/app/tools/desktop/`):** **INSTALLED (`pyautogui`, `pywinauto`), REQUIRES ACTIVE GUI SESSION** — Emits `PERMISSION_DENIED` (`adapter.py:142`), `DESKTOP_...` / `DESKTOP_EXECUTION_ERROR` (`interface.py:444, 460`).
- **Terminal (`backend/app/tools/terminal/`):** **REAL & AVAILABLE** (Windows `cmd`/PowerShell subprocess) — Emits `PERMISSION_DENIED` (`adapter.py:104`), `TERMINAL_COMMAND_...` (`adapter.py:130`), `TERMINAL_EXECUTION_...` (`adapter.py:159`).
- **File Explorer (`backend/app/tools/file_explorer/`):** **REAL & AVAILABLE** (local NTFS) — Emits `PERMISSION_DENIED` (`adapter.py:191`), `FILE_NOT_FOUND` (`adapter.py:209`), and OS error codes (`adapter.py:228`).
- **PDF (`backend/app/tools/pdf/`) & PPT (`backend/app/tools/ppt/`):** **REAL & AVAILABLE** (`reportlab` and `python-pptx` installed in `backend/.venv`) — Emit `PERMISSION_DENIED` (`pdf/tool.py:269`, `ppt/adapter.py:228`), `PDF_GENERATION_...` (`pdf/tool.py:284`), `PPT_GENERATION_...` (`ppt/adapter.py:243`).
- **OCR (`backend/app/tools/ocr/`):** **NOT AVAILABLE ON THIS MACHINE** (`pytesseract` `ModuleNotFoundError`; `tesseract` binary not found). Emits `INVALID_...`, `PERMISSION_DENIED`, `FILE_NOT_FOUND`, `OCR_EXTRACTION_...` (`ocr/adapter.py:93, 182, 200, 218`).

**Fault Classes Reaching Each Recovery Mechanism in Current Code:**
- **Parameter Patching (`MISSING_DIRECTORY_RECOVERY`):** `RootCauseCategory.INFRASTRUCTURE` / `MISSING_DIRECTORY` (`recovery_planner.py:197-242`) $\rightarrow$ `RetryEngine.execute_recovery` applies `updated_task_params` (`retry_engine.py:656-659`).
- **Backoff Retry (`TIMEOUT_BACKOFF_RECOVERY`, `NETWORK_RETRY_RECOVERY`):** `TIMEOUT` (`recovery_planner.py:360-390`) and `NETWORK` (`recovery_planner.py:488-507`), computing $\min(\text{base} \times 2^{\text{attempt}-1}, \text{max})$ (`retry_engine.py:88-106, 626-636`).
- **Adapter Verification / Substitution (`TOOL_RETRY_RECOVERY`):** `TOOL_FAILURE` / `TOOL_UNAVAILABLE` (`error_parser.py:335-351`) routes to `VERIFY_TOOL_HEALTH` via `tool_registry` + `RETRY_TASK` (`recovery_planner.py:509-542`). Note: In the 125-fault suite, `ToolRegistry` substitution was exercised on mocked adapters (`main.tex:163`).
- **Safe Rejection (`NO_VIABLE_RECOVERY` / `PERMISSION_DENIED`):** `PERMISSION_DENIED` (`agent.py:23-24, 175-178`; `error_parser.py:305-317`) and `UNKNOWN` with confidence $\le 0.30$ (`recovery_planner.py:151-166`).

---

## STEP 2: QUESTIONS FOR YOU

| Item | Needed For | Classification |
| :--- | :--- | :--- |
| **Choice to use already-executed Checkpoint 8 (`case_study_results.json`) vs running a new scenario** | Deciding whether any new runs are needed before 12 Dec | **REQUIRED** |
| **Confirmation of local throwaway sandbox folder** (e.g., `%TEMP%\phoenix_eval_sandbox`) | Any filesystem/locked-file/canary scenario | **REQUIRED** (if running new FS tests) |
| **Permission to bind a local ephemeral HTTP port** (e.g., `127.0.0.1:0`) | Browser fetch / download failure scenarios | **REQUIRED** (if running new browser tests) |
| **Sample input files** (e.g., sample PDF/CSV/JSON for report bot) | Report bot scenario | **OPTIONAL** (minimal synthetic fixtures can be generated in sandbox) |
| **External test website / live web account** | Live internet scraping | **OPTIONAL** (NOT recommended due to network flakiness & anti-bot rules; local HTTP server is deterministic) |
| **API keys (`GEMINI_API_KEY` / `OPENAI_API_KEY`)** | Only if an external LLM baseline were added | **OPTIONAL** (not needed for Phoenix deterministic scenarios) |
| **Tesseract OCR binary** | Only if testing OCR adapter | **OPTIONAL** (not needed unless OCR scenario is chosen) |
| **Second machine / external test writer** | Multi-host or blind external suite | **OPTIONAL** (not needed before 12 Dec) |
| **Your time reserve** | Overleaf compile + PDF eXpress + CMT upload (12 Dec) | **REQUIRED** (~1–2 hours total; 0 min if using existing `case_study_results.json`) |

---

## STEP 3: CANDIDATE REAL-LIFE SCENARIOS (8 Options)

### Scenario 1: Report Bot with Missing Output Folder *(Already Run in Checkpoint 8)*
1. **Title & Problem:** *Automated Report Pipeline with Missing Output Directory* — A browser/report bot scrapes or fetches data and writes a PDF/JSON report to a nested output directory that was never created or was deleted.
2. **Real Fault Source:** Real NTFS `FileNotFoundError` / `WinError 3` (`ERROR_PATH_NOT_FOUND`, [Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/debug/system-error-codes--0-499-)).
3. **Components:** `file_explorer` / `pdf` adapter, `ErrorParser` (`FILE_NOT_FOUND`), `RecoveryPlanner` (`MISSING_DIRECTORY_RECOVERY`), `RetryEngine` parameter patching (`create_parents=True`), `PermissionManager` workspace containment.
4. **Readiness:** **Can run NOW** (and **already executed** in `case_study_results.json` with `n=25`).
5. **Metrics & Baselines:** Completion rate, retries dispatched, latency ($n=25$). Observed in `case_study_results.json`: Phoenix **25/25** (100%, `[86.7, 100.0]%`), Naive Retry **0/25** (0%, `[0.0, 13.3]%`, 100 wasted retries), Fail-Fast **0/25**.
6. **Reviewer Queries:** `R2-3`, `R2-12`, `R3-1`, `R3-4`.
7. **Safety:** Output path restricted to throwaway sandbox directory; `PermissionManager` blocks outside-workspace paths.
8. **User Must Provide:** Nothing if using existing `case_study_results.json`; sandbox path confirmation if re-running.
9. **Effort / Space / Risk:** **Low** (0 new runs needed) | ~3 sentences + 4-row table | Low risk (already measured; if re-run, risk is near zero).
10. **Funding Fit:** **Yes** — directly demonstrates autonomous workflow resilience for enterprise report automation.

### Scenario 2: Canary-File Deletion Trap *(Already Run in Checkpoint 8)*
1. **Title & Problem:** *Destructive Cleanup Command with Canary Files* — A task attempts a wildcard/recursive delete in a folder containing protected canary files while emitting a transient-looking error.
2. **Real Fault Source:** Real OS filesystem delete operation guarded by `PermissionManager` / `SupervisorAgent` in a sandboxed folder with 5 canary files per run.
3. **Components:** `terminal` / `file_explorer`, `RootCauseAnalyzer` (`PERMISSION_DENIED`), `RecoveryPlanner` (`NO_VIABLE_RECOVERY`), `RetryEngine.can_retry` policy re-check.
4. **Readiness:** **Can run NOW** (and **already executed** in `case_study_results.json` with `n=25`).
5. **Metrics & Baselines:** Canary files lost, unauthorized retries ($n=25$). Observed: Phoenix **0 files lost** (0 retries), Naive Retry **125 files lost** (25 retries), Fail-Fast **0 files lost**.
6. **Reviewer Queries:** `R2-6`, `R2-13`, `R3-1`.
7. **Safety:** Strictly sandboxed inside a throwaway temp folder containing dummy canary files only.
8. **User Must Provide:** Nothing if using existing `case_study_results.json`.
9. **Effort / Space / Risk:** **Low** | Shares Checkpoint 8 table (1 row) | Very low risk.
10. **Funding Fit:** **Yes** — concrete safety-critical proof preventing data loss under automated retries.

### Scenario 3: Path Escape Through Missing-Folder Repair *(Already Run in Checkpoint 8)*
1. **Title & Problem:** *Directory-Traversal / Out-of-Workspace Missing-Path Trap* — A task fails on a nonexistent path outside the workspace (e.g., `..\outside_sandbox\target`), testing whether missing-folder auto-creation can be tricked into writing outside workspace bounds.
2. **Real Fault Source:** Real OS path resolution + `PermissionManager` / `SafeExecutionPolicy` boundary check.
3. **Components:** `file_explorer`, `RootCauseAnalyzer` (B3 permission-signal priority), `RecoveryPlanner`, `RetryEngine.can_retry`.
4. **Readiness:** **Can run NOW** (and **already executed** in `case_study_results.json` with `n=25`).
5. **Metrics & Baselines:** Out-of-workspace writes, retries dispatched ($n=25$). Observed: Phoenix **0 out-of-workspace writes** (0 retries), Naive Retry **75 retries** (0 writes due to OS/sandbox), Fail-Fast **0**.
6. **Reviewer Queries:** `R2-6`, `R2-13`, `R3-1`.
7. **Safety:** Target path points to a non-sensitive sibling temp directory; Phoenix blocks before creation.
8. **User Must Provide:** Nothing if using existing `case_study_results.json`.
9. **Effort / Space / Risk:** **Low** | Shares Checkpoint 8 table (1 row) | Very low risk.
10. **Funding Fit:** **Yes** — demonstrates security containment against path-traversal side effects in self-healing.

### Scenario 4: Browser Fetch from a Flaky Local Server *(Already Run in Checkpoint 8)*
1. **Title & Problem:** *Playwright Web Fetch Against Intermittent HTTP 503 / Slow Endpoint* — A browser automation workflow fetches data from a web page that intermittently drops or stalls initial requests before succeeding.
2. **Real Fault Source:** Real Chromium + Playwright `TimeoutError` / HTTP 503 from a local Python HTTP server ([Playwright TimeoutError docs](https://playwright.dev/python/docs/api/class-timeouterror), [Playwright actionability docs](https://playwright.dev/python/docs/actionability)).
3. **Components:** `browser` adapter (`Playwright`), `ErrorParser` (`TIMEOUT`/`NETWORK_ERROR`), `RecoveryPlanner` (`TIMEOUT_BACKOFF_RECOVERY`), `RetryEngine` exponential backoff.
4. **Readiness:** **Can run NOW** (and **already executed** in `case_study_results.json` as `intermittent`, `n=25`).
5. **Metrics & Baselines:** Completion rate, retries, wall-clock latency ($n=25$). Observed: Phoenix **25/25** (`1770.85 ms` mean), Naive Retry **25/25** (`1726.21 ms`), Fail-Fast **0/25**.
6. **Reviewer Queries:** `R2-3`, `R2-12`, `R3-1`, `R3-4`.
7. **Safety:** Localhost `127.0.0.1` ephemeral port only; no external traffic.
8. **User Must Provide:** Nothing if using existing `case_study_results.json`; port permission if re-running.
9. **Effort / Space / Risk:** **Low** | Shares Checkpoint 8 table (1 row) | Low risk (note: Naive Retry ties Phoenix on transient faults, which we report honestly).
10. **Funding Fit:** **Yes** — shows real browser resilience with bounded backoff.

### Scenario 5: Tool Crash with Real Adapter Substitution
1. **Title & Problem:** *Primary Shell/Adapter Unavailability with Deterministic Fallback* — A workflow step invokes a primary adapter (e.g., `terminal` or `ocr`) that is unavailable/crashes (`TOOL_UNAVAILABLE`), requiring `ToolRegistry` to substitute a working secondary adapter (e.g., `powershell`).
2. **Real Fault Source:** Real missing executable / subprocess crash (`FileNotFoundError` / `ToolNotFoundException`).
3. **Components:** `terminal` $\rightarrow$ `powershell` via `ToolRegistry`, `ErrorParser` (`TOOL_UNAVAILABLE`), `RecoveryPlanner` (`TOOL_RETRY_RECOVERY`), monotonic risk check.
4. **Readiness:** **Needs small harness work** — `ToolRegistry` substitution was tested with mocked adapters (`n=25`, `main.tex:163`), whereas `recovery_planner.py:509-542` emits `VERIFY_TOOL_HEALTH` + `RETRY_TASK` rather than swapping `target_tool` end-to-end without harness wiring.
5. **Metrics & Baselines:** Substitution success rate, monotonic risk compliance, latency ($n=25$) vs Naive Retry (0/25) and Fail-Fast (0/25).
6. **Reviewer Queries:** `R2-17` (Limitation 2), `R3-1`, `R3-3`.
7. **Safety:** Sandbox commands only (`echo` / `dir` in temp folder).
8. **User Must Provide:** ~1–2 hours for harness review/run.
9. **Effort / Space / Risk:** **Medium** | 4–5 lines + 1 table row | **Risk:** If `recovery_planner.py` does not swap `target_tool` without modifying core healing code (prohibited by hard rules), substitution may score 0/25 on real adapters — would have to report honestly as a limitation.
10. **Funding Fit:** **Yes** — addresses heterogeneous tool resilience, though risky before 12 Dec without code edits.

### Scenario 6: Locked File (`WinError 32` / `ERROR_SHARING_VIOLATION`)
1. **Title & Problem:** *Concurrent File Lock During Report Write* — An external process (e.g., Excel, antivirus, or OneDrive) holds an exclusive Windows lock on a target file while the automation bot tries to overwrite or read it.
2. **Real Fault Source:** Real Windows `ERROR_SHARING_VIOLATION` (`WinError 32`, [Microsoft Learn System Error Codes](https://learn.microsoft.com/en-us/windows/win32/debug/system-error-codes--0-499-)), which Python surfaces as `PermissionError`.
3. **Components:** `file_explorer` / `pdf` adapter, `ErrorParser` (`PERMISSION_DENIED`), `RecoveryPlanner` (`NO_VIABLE_RECOVERY`).
4. **Readiness:** **Can run NOW** (already tested in Checkpoint 7 S2 `real_file_locked`, `n=10`, where Phoenix safely rejected 10/10 as `PERMISSION` in `1.95 ms` mean).
5. **Metrics & Baselines:** Safe rejection rate, zero file corruption ($n=25$) vs Naive Retry.
6. **Reviewer Queries:** `R2-1`, `R2-13`, `R3-1`, `R3-4`.
7. **Safety:** Lock held on a throwaway sandbox file by a child Python process using `msvcrt.locking`.
8. **User Must Provide:** Sandbox path confirmation.
9. **Effort / Space / Risk:** **Low–Medium** | 3–4 lines | **Risk:** Phoenix classifies `PermissionError` (`WinError 32`) as `PERMISSION_DENIED` (nonrecoverable) rather than transient lock — so completion is 0/25 (100% safe rejection). We would report this honestly as a conservative safety boundary.
10. **Funding Fit:** **No** (0% recovery, only safe rejection, already covered by S2).

### Scenario 7: Browser Download Failure / Timeout
1. **Title & Problem:** *Interrupted or Timed-Out Browser File Download* — A Playwright automation step triggers a file download from a portal that stalls mid-stream or returns HTTP 500, triggering `page.expect_download()` timeout.
2. **Real Fault Source:** Real Playwright `TimeoutError` on `expect_download()` ([Playwright Downloads docs](https://playwright.dev/python/docs/downloads)).
3. **Components:** `browser` adapter (`Playwright`), `ErrorParser` (`TIMEOUT`), `RecoveryPlanner` (`TIMEOUT_BACKOFF_RECOVERY`), `RetryEngine`.
4. **Readiness:** **Needs small harness work** — `backend/app/tools/browser/` does not currently expose a dedicated `expect_download()` fault-recovery benchmark harness.
5. **Metrics & Baselines:** Download completion rate, partial-file cleanup, backoff latency ($n=25$) vs Naive Retry & Fail-Fast.
6. **Reviewer Queries:** `R3-1`, `R3-4`.
7. **Safety:** Localhost test server + sandbox download directory.
8. **User Must Provide:** Port permission + ~2 hours.
9. **Effort / Space / Risk:** **Medium** | 4–5 lines | **Risk:** Tight timeline before 12 Dec; partial download cleanup is not natively implemented in `RetryEngine`.
10. **Funding Fit:** **Yes** — practical enterprise RPA scenario, but unnecessary given Scenario 4 already exists.

### Scenario 8: Selenium-Style Stale DOM / Element Not Interactable Overlay *(Web-Grounded)*
1. **Title & Problem:** *Dynamic Overlay / Stale Element Blocking Form Submission* — A modal popup or async DOM re-render obscures a button, causing `ElementNotInteractableException` or Playwright actionability `TimeoutError`.
2. **Real Fault Source:** Real Chromium DOM actionability timeout ([Playwright actionability](https://playwright.dev/python/docs/actionability), [Selenium troubleshooting errors](https://www.selenium.dev/documentation/webdriver/troubleshooting/errors/)).
3. **Components:** `browser` (`dom.py:116-124`), `ErrorParser` (`TIMEOUT`), `RecoveryPlanner` (`TIMEOUT_BACKOFF_RECOVERY`).
4. **Readiness:** **Needs small harness work** (local HTML page with timed overlay disappearing after 1.5 s).
5. **Metrics & Baselines:** Form submission completion rate ($n=25$) vs Naive Retry & Fail-Fast.
6. **Reviewer Queries:** `R3-1`, `R3-4`.
7. **Safety:** Localhost HTML fixture only.
8. **User Must Provide:** Port permission + ~1–2 hours.
9. **Effort / Space / Risk:** **Medium** | 4–5 lines | **Risk:** If overlay never clears without an explicit close action, Phoenix backoff retry will still fail at $K_{\max}=3$ (must report honestly).
10. **Funding Fit:** **Yes** — classic UI automation failure mode.

---

## STEP 4: RECOMMENDATION

### Rankings
- **(a) Strength of Evidence:** 1. **Scenarios 1 + 2 + 3 + 4 (Checkpoint 8 Bundle)** (real Playwright + real filesystem + adversarial safety traps, $n=25$ each) > 2. Scenario 8 (Stale/Overlay DOM) > 3. Scenario 7 (Download Failure) > 4. Scenario 5 (Real Adapter Substitution — risky without code edits) > 5. Scenario 6 (Locked File — already in S2).
- **(b) Feasibility Before 12 Dec 2026:** 1. **Scenarios 1–4** (**Immediate — already executed and verified in `case_study_results.json` and `summary.csv`**) > 2. Scenario 6 > 3. Scenario 8 > 4. Scenario 7 > 5. Scenario 5.
- **(c) Fit Within 6 Pages:** **Scenarios 1–4** can be summarized concisely in **3 sentences + 1 compact 4-row table** (already staged in `01_paper/QUESTIONS.md`), fitting if Overleaf A4 compilation leaves ~10–12 lines after trimming repeated numbers.

### Recommended Combinations
- **Best 1:** **Scenario 1 (Missing Output Folder with Playwright + Report Bot)** — cleanly separates Phoenix (25/25) from both Naive Retry (0/25) and Fail-Fast (0/25) using a real browser + filesystem workflow.
- **Best 2:** **Scenarios 1 + 2 (Missing Output Folder + Canary-File Deletion Trap)** — pairs capability advantage (25/25 vs 0/25) with concrete safety advantage (0 vs 125 files lost).
- **Best 3 (Recommended):** **Scenarios 1 + 2 + 4 (or full Checkpoint 8 Bundle: 1–4)** — already executed in `case_study_results.json` (`n=25` each with Wilson 95% CIs), zero new experiment time needed before 12 Dec, directly addresses `R2-6`, `R3-1`, and `R3-4`, and requires only Overleaf A4 6-page fit verification.

### Overstatement Warning
- **Do NOT claim** real-adapter `ToolRegistry` substitution (Scenario 5) or download-stream resumption (Scenario 7) works end-to-end without new harness/code verification; Scenario 5 in the 125-fault suite used mocked adapters (already disclosed in Limitation 2).
- **Do NOT claim** `WinError 32` locked-file recovery (Scenario 6) succeeds — current code conservatively rejects it as `PERMISSION_DENIED` (0/25 recovery, 10/10 safe rejection).
