# REVIEWER_MATRIX_FINAL.md — Final Reviewer Query Verification (Post Fix Round)

**Evaluated File (Full):** `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\01_paper\main.tex`  
**SHA-256 (`main.tex`):** `76568709932230B3AC9209D50E5FB48E411FD571FC47823D59244F38DD117030`  
**Evaluated File (Short):** `D:\PROJECTS\Major\NQCOMP2027_756_FINAL\01_paper\main_short.tex`  
**SHA-256 (`main_short.tex`):** `D937731FAEE49F919B95A03C8AB1965BB40147D75903A0A0793603AFC3A6DE17`  
**Note:** `reviews_NQCOMP.txt` was not found on disk; evaluated against the full Reviewer 2 (`R2-1`–`R2-18`) and Reviewer 3 (`R3-1`–`R3-4`) query list and checklist items `a`–`m`.

---

## Specific Checklist Items (`a`–`m`)

| Item | Requirement | Yes / No | Location & First 12 Words in `FINAL main.tex` |
| :---: | :--- | :---: | :--- |
| **a** | Abstract states recoverable rate, safe-rejection rate, and overall rate side by side | **YES** | Abstract: *"Reliable execution in multi-agent desktop automation requires robust error mitigation beyond raw..."* (states 75 of 75, 50 of 50, and 75 of 125 side by side) |
| **b** | Naive-retry and fail-fast baselines with Wilson intervals | **YES** | Sec. V.D & Table II: *"Table~\ref{tab:empirical_recovery_rates} summarizes performance across Phoenix, Naive Retry, and Fail-Fast:"* |
| **c** | SD or IQR, run count, and repeat count for latency | **YES** | Sec. V.E & Table III: *"Recovery latencies were measured in a single unified run with telemetry tracing..."* ($n=2250/100/3750$, $R=30$, SD & IQR) |
| **d** | Experiment description (corpus, DAG size, OS & versions, injection mechanism, per-class $n$, seeds) & repository link | **YES** | Experiment desc **YES** (Sec. V.A: *"All experiments were conducted on a workstation equipped with an AMD Ryzen..."*); Repository link **YES** (`https://github.com/KAUSHALK123/AetherPhoenix.git`, tag `paper-freeze-v4`) |
| **e** | Boundary of safety claim and handling of out-of-taxonomy faults | **YES** | Sec. V.G (`Coverage Scope`): *"Bounded backoff targets transient timeouts (as in the local-server case study). In..."* + Sec. V.A/V.B/VI |
| **f** | Classic fault-tolerance related work paragraph with verified references | **YES** | Sec. II: *"Phoenix Agents builds upon classical principles of dependable computing. Avi\v{z}ienis et al.~\cite{avizienis2004}..."* (`[8]`–`[11]`, Avi\v{z}ienis `"define a taxonomy of faults, errors, and failures"`, Sagas `"for long-lived transactions, using compensating sub-transactions"`) |
| **g** | One comparison table (mechanism, taxonomy, safety handling, retry policy) or explicit reason removed | **YES** | Table I (`tab:comparison`): Approach, Recovery Method, Fault Scope, Safety Guard (determinism column removed per `R2-9`, abbreviations expanded) |
| **h** | Ordering-guarantee sentence for concurrency | **YES** | Sec. IV.A: *"Phoenix Agents uses an in-process asynchronous publish--subscribe EventBus for event delivery, while..."* (single-threaded `asyncio` loop, per-task dict, atomic RMW) |
| **i** | 75-of-75 result introduced together with the overall figure | **YES** | Abstract, Sec. V.B, Table II, Sec. VII.A |
| **j** | Playwright case study (paragraph and table) PRESENT in `main.tex` | **YES** | Sec. V.G & Table IV (`tab:case_study`): *"We evaluated Phoenix on a local test server using the real Playwright..."* *(Note: `main_short.tex` omits the paragraph per D14 Cut 3 while keeping Table IV)* |
| **k** | Paragraph on sourced real failure classes + scope statement on popups, CAPTCHAs, closed contexts | **YES** | Intro (`[2]`–`[5]`): *"Such failures are common in practice. Async wait issues caused 105 of..."* + Sec. V.G `Coverage Scope` |
| **l** | Larger workflow graphs (10 and 20 tasks) and extra fault types reported | **YES** | Sec. V.G (S3, S4): *"Beyond the synthetic suite, three scenario experiments evaluated broader coverage:"* |
| **m** | Every Reviewer 3 request, including real browser or desktop scenarios | **YES / PARTLY** | `R3-1`, `R3-2`, `R3-3` **ADDRESSED**; `R3-4` **PARTLY** (S2–S4 + Table IV Playwright case study present; live open-web DOM chaos in Future Work) |

---

## Full Reviewer Query Matrix

| ID | Status | Section / Table / Eq. (`FINAL main.tex`) | First 12 Words | Evidence File |
| :--- | :---: | :--- | :--- | :--- |
| **R2-1** | **PARTLY** | Abstract, Sec. V.A, V.B, V.G (S4), VI | *"Reliable execution in multi-agent desktop automation requires robust error mitigation beyond raw..."* | `summary.csv` (Rows 22, 40–44), `checkpoint7_results.json` |
| **R2-2** | **PARTLY** | Sec. II (Table I), Sec. V.D, Table II, Sec. VI | *"Table~\ref{tab:empirical_recovery_rates} summarizes performance across Phoenix, Naive Retry, and Fail-Fast:"* | `summary.csv` (Rows 14–22, 50), `checkpoint6_results.json` |
| **R2-3** | **ADDRESSED** | Sec. V.A (`https://github.com/KAUSHALK123/AetherPhoenix.git`) | *"All experiments were conducted on a workstation equipped with an AMD Ryzen..."* | `summary.csv`, `REPO_LINK_SENTENCE.md` |
| **R2-4** | **ADDRESSED** | Sec. I, Sec. II, Sec. V.E, Table III | *"Recovery latencies were measured in a single unified run with telemetry tracing..."* | `summary.csv` (Rows 2–13), `step0_latencies.json` |
| **R2-5** | **ADDRESSED** | Table II, Sec. V.B, V.D, V.E, Table III, V.G | *"Empirical Fault Recovery and Safe Rejection Breakdown Across 125 Controlled Injections"* | `summary.csv`, `step0_latencies.json` |
| **R2-6** | **PARTLY** | Sec. V.A, Sec. V.F, Sec. V.G (Table IV), Sec. VI | *"In an adversarial safety test evaluating 25 developer-written destructive or privilege-escalating..."* | `summary.csv` (Rows 47, 51, 54–56), `case_study_results.json` |
| **R2-7** | **ADDRESSED** | Sec. VII.B (Future Work 1) | *"Future research will expand Phoenix Agents along three directions: (1)~Topological DAG Replanning..."* | `experiments/PHASE1.md` (§5) |
| **R2-8** | **ADDRESSED** | Sec. II (`Foundations in Classic Fault Tolerance`) | *"Phoenix Agents builds upon classical principles of dependable computing. Avi\v{z}ienis et al.~\cite{avizienis2004}..."* | `main.tex` (`[8]`–`[11]`) |
| **R2-9** | **ADDRESSED** | Table I, Table II, Table III, Sec. V.E | *"Architectural Comparison of Agent Recovery Frameworks"* | `main.tex`, `03_DEVIATION_LOG.md` |
| **R2-10** | **ADDRESSED** | Sec. I, Sec. II (`[20]` Wu et al.) | *"While recent research explores self-healing via Large Language Models (LLMs)---such as reflective..."* | `main.tex` |
| **R2-11** | **ADDRESSED** | Abstract, Sec. I (Contribution 4), Sec. V.B | *"Measures recovery success strictly across the 75 recoverable-by-design faults (Timeout, Missing..."* | `summary.csv` (Rows 19, 22) |
| **R2-12** | **ADDRESSED** | Sec. V.A | *"All experiments were conducted on a workstation equipped with an AMD Ryzen..."* | `summary.csv`, `checkpoint6_results.json` |
| **R2-13** | **ADDRESSED** | Sec. III.B, Sec. V.A, V.B, V.G (`Coverage Scope`), VI | *"Bounded backoff targets transient timeouts (as in the local-server case study). In..."* | `summary.csv`, `REAL_FAILURE_COVERAGE.md` |
| **R2-14** | **ADDRESSED** | Sec. IV.A, Sec. V.F | *"Phoenix Agents uses an in-process asynchronous publish--subscribe EventBus for event delivery, while..."* | `UPGRADE_NOTES.md` (U1, U2), `summary.csv` (Rows 48–49) |
| **R2-15** | **ADDRESSED** | Abstract, Sec. V.B, Table II, Sec. VII.A | *"Across 125 controlled fault injections, Phoenix recovered 75/75 recoverable-by-design faults (100.0\%)..."* | `summary.csv` (Rows 19, 22) |
| **R2-16** | **PARTLY** | References (`[1]`–`[20]`) | *"S.~Bajoria et al., ``From language models to agentic AI..."* | `main.tex` (`bajoria2026` `[1]` resolved to `10.1007/s12559-026-10619-1`; `garcia2026` `[18]` awaits user choice) |
| **R2-17** | **ADDRESSED** | Sec. IV.C, Sec. V.A, V.G (`Coverage Scope`), Sec. VI | *"Several operational limitations should be highlighted:"* | `summary.csv` (Rows 50–51), `REAL_FAILURE_COVERAGE.md` |
| **R2-18** | **ADDRESSED** | Sec. V.A, Table II, Sec. V.E, Table III | *"To evaluate repeatability, each configuration was executed across 30 independent randomized repeats..."* | `summary.csv` (Rows 2–11), `step0_latencies.json` |
| **R3-1** | **ADDRESSED** | Sec. V.G (S2–S4, Table IV Playwright Case Study) | *"We evaluated Phoenix on a local test server using the real Playwright..."* | `checkpoint7_results.json`, `case_study_results.json`, `summary.csv` |
| **R3-2** | **ADDRESSED** | Sec. VII.B (Future Work 1) | *"Future research will expand Phoenix Agents along three directions: (1)~Topological DAG Replanning..."* | `experiments/PHASE1.md` (§5) |
| **R3-3** | **ADDRESSED** | Sec. II (Table I), Sec. V.D (Table II) | *"Architectural Comparison of Agent Recovery Frameworks"* | `main.tex`, `summary.csv` |
| **R3-4** | **PARTLY** | Sec. I (`[2]`–`[5]`), Sec. V.G (S2–S4, Table IV, Scope), Sec. VII.B | *"Such failures are common in practice. Async wait issues caused 105 of..."* | `checkpoint7_results.json`, `case_study_results.json`, `REAL_FAILURE_COVERAGE.md` |
